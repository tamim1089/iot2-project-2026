"""
CEN425 unified Pi service — scanner + registration agent in ONE process.

Why this exists: the Pi camera can only be held by one process. Running the
scanner and a separate registration agent fights over the camera. This single
service owns the camera and does BOTH:

  • Attendance scanning (motion → QR → face → mark), pushing live to Supabase.
  • Registration on demand: when the web console queues a `register` command,
    the service captures 5 samples from the SAME camera feed, saves the
    template, and flips the student's badge to "Registered" in the UI.
  • Also handles `remove_face` and `sync_roster` commands.

Run it instead of run.sh when you want the full UI experience:
  set -a; source .env; set +a
  python pi_service.py

If SUPABASE_URL / SUPABASE_SERVICE_KEY are not set it still works as a pure
local scanner (no UI commands, Excel only).
"""
import json
import logging
import os
import sys
import threading
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pandas as pd
from pyzbar.pyzbar import decode as zbar_decode

from gpiozero import LED, MotionSensor
from picamera2 import Picamera2
from RPLCD.i2c import CharLCD

from config import (
    EXCEL_FILE, YUNET_MODEL, SFACE_MODEL, FACES_DIR,
    GREEN_LED_PIN, RED_LED_PIN,
    LCD_I2C_ADDRESS, LCD_I2C_EXPANDER, LCD_PORT, LCD_COLS, LCD_ROWS,
    CAM_WIDTH, CAM_HEIGHT,
    MOTION_WARMUP_FRAMES, MOTION_AREA_THRESHOLD, MOTION_DOWNSCALE,
    SCAN_WINDOW_S, SCAN_COOLDOWN_S, IDLE_FRAME_INTERVAL_S,
    YUNET_INPUT_SIZE, YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
    SAME_FACE_COSINE_THRESHOLD, FACE_ACCEPT_SCORE, FACE_WAIT_S,
    LATE_THRESHOLD_MINUTES, REGISTER_SAMPLES,
    USE_PIR, PIR_PIN, PIR_WARMUP_S,
)
import supabase_sync as sb

logging.basicConfig(filename="anomalies.log", level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
FACES_DIR.mkdir(exist_ok=True)

# ---------------- Supabase REST (for commands + registration status) -------
SB_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SB_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
def sb_enabled(): return bool(SB_URL and SB_KEY)
def now_iso(): return datetime.now(timezone.utc).isoformat()

def sb_req(method, path, body=None, params="", merge=False):
    url = f"{SB_URL}/rest/v1/{path}{params}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("apikey", SB_KEY)
    req.add_header("Authorization", f"Bearer {SB_KEY}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Prefer", "resolution=merge-duplicates" if merge else "return=representation")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            txt = r.read().decode()
            return json.loads(txt) if txt else []
    except urllib.error.HTTPError as e:
        print(f"  [sb] HTTP {e.code}: {e.read().decode()[:160]}")
        return None
    except Exception as e:
        print(f"  [sb] {e}")
        return None

def poll_command():
    if not sb_enabled(): return None
    res = sb_req("GET", "commands", params="?status=eq.pending&order=created_at.asc&limit=1")
    return res[0] if res else None

def set_command(cid, status, result=""):
    sb_req("PATCH", "commands",
           body={"status": status, "result": result, "updated_at": now_iso()},
           params=f"?id=eq.{cid}")

def upsert_registration(sid, registered, count):
    sb_req("POST", "registrations",
           body={"student_id": sid, "registered": registered, "sample_count": count,
                 "registered_at": now_iso() if registered else None},
           params="?on_conflict=student_id", merge=True)

# ---------------- models ----------------
def _load_models():
    if not YUNET_MODEL.exists() or not SFACE_MODEL.exists():
        sys.exit("Missing model files. Run ./download_models.sh")
    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", YUNET_INPUT_SIZE,
                                    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD)
    rec = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")
    return det, rec
face_detector, face_recognizer = _load_models()
print("✓ YuNet + SFace loaded")

# ---------------- camera grabber ----------------
class CameraGrabber(threading.Thread):
    def __init__(self, cam):
        super().__init__(daemon=True)
        self.cam = cam; self._frame = None
        self._lock = threading.Lock(); self._running = True
    def run(self):
        while self._running:
            try:
                f = self.cam.capture_array()
                if f is not None and f.ndim == 3 and f.shape[2] == 4:
                    f = f[:, :, :3]
                with self._lock:
                    self._frame = f
            except Exception:
                time.sleep(0.05)
    def latest(self, timeout=2.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                f = self._frame
            if f is not None: return f
            time.sleep(0.01)
        return None
    def stop(self): self._running = False

class LCDCache:
    """Self-healing LCD: retries init while running; never crashes on I2C errors."""
    def __init__(self, lcd):
        self.lcd = lcd; self._current = (None, None); self._next_try = 0.0
    def _ensure(self):
        if not isinstance(self.lcd, _NullLCD):
            return
        _now = time.time()
        if _now < self._next_try:
            return
        self._next_try = _now + 5.0
        try:
            self.lcd = CharLCD(i2c_expander=LCD_I2C_EXPANDER, address=LCD_I2C_ADDRESS,
                               port=LCD_PORT, cols=LCD_COLS, rows=LCD_ROWS)
            print('\u2713 LCD recovered')
            self._current = (None, None)
        except OSError:
            pass
    def show(self, l1, l2=""):
        self._ensure()
        t = (l1[:LCD_COLS], l2[:LCD_COLS])
        if t == self._current: return
        try:
            self.lcd.clear(); self.lcd.write_string(t[0])
            self.lcd.cursor_pos = (1, 0); self.lcd.write_string(t[1])
            self._current = t
        except OSError:
            self.lcd = _NullLCD(); self._next_try = time.time() + 5.0
    def clear(self):
        try: self.lcd.clear()
        except OSError: self.lcd = _NullLCD(); self._next_try = time.time() + 5.0
        self._current = (None, None)

green_led = LED(GREEN_LED_PIN); red_led = LED(RED_LED_PIN)
pir = MotionSensor(PIR_PIN) if USE_PIR else None
class _NullLCD:
    def clear(self): pass
    def write_string(self, s): pass
    cursor_pos = (0, 0)

def _init_lcd(attempts=5, delay=0.4):
    for _i in range(attempts):
        try:
            _d = CharLCD(i2c_expander=LCD_I2C_EXPANDER, address=LCD_I2C_ADDRESS,
                         port=LCD_PORT, cols=LCD_COLS, rows=LCD_ROWS)
            print('✓ LCD ready')
            return _d
        except OSError as _e:
            print(f'  LCD init {_i+1}/{attempts} failed ({_e})')
            time.sleep(delay)
    print('⚠ LCD unavailable after retries — running without display')
    return _NullLCD()

_lcd = _init_lcd()
lcd = LCDCache(_lcd)
_clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
def flash(led, s): led.on(); time.sleep(s); led.off()

# ---------------- vision ----------------
def decode_qr(bgr):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    qrs = zbar_decode(gray)
    if not qrs:
        qrs = zbar_decode(_clahe.apply(gray))
    if qrs:
        return qrs[0].data.decode("utf-8", errors="ignore")
    return None

def detect_face_feature(bgr):
    h, w = bgr.shape[:2]
    face_detector.setInputSize((w, h))
    _, raw = face_detector.detect(bgr)
    if raw is None or len(raw) == 0:
        return 0, None, 0.0
    biggest = max(raw, key=lambda f: f[2] * f[3])
    score = float(biggest[14])
    aligned = face_recognizer.alignCrop(bgr, biggest)
    return len(raw), face_recognizer.feature(aligned).copy(), score

def cosine(a, b): return face_recognizer.match(a, b, cv2.FaceRecognizerSF_FR_COSINE)
def face_path(sid): return FACES_DIR / f"{sid}.npy"
def load_face(sid):
    p = face_path(sid); return np.load(p) if p.exists() else None
def save_face(sid, feat): np.save(face_path(sid), feat)
def find_owner_of_face(feat):
    for npy in FACES_DIR.glob("*.npy"):
        if cosine(feat, np.load(npy)) >= SAME_FACE_COSINE_THRESHOLD:
            return npy.stem
    return None

# ---------------- excel ----------------
_df_cache = None
def _load_df():
    global _df_cache
    if _df_cache is None:
        _df_cache = pd.read_excel(EXCEL_FILE)
        # keep text columns as strings so assigning 'Late'/timestamps never warns
        for col in ["Attendance", "ArrivalStatus", "ScanTime", "Notes", "Token", "QR_File", "Email"]:
            if col in _df_cache.columns:
                _df_cache[col] = _df_cache[col].fillna("").astype(str).replace("nan", "")
    return _df_cache
def _save_df():
    if _df_cache is not None:
        _df_cache.to_excel(EXCEL_FILE, index=False)

def lookup_student(token):
    df = _load_df()
    hit = df[df["Token"] == token]
    if hit.empty: return None
    r = hit.iloc[0]
    return str(r["StudentID"]), str(r["StudentName"]), str(r["SessionID"])

def student_name(sid):
    df = _load_df()
    m = df["StudentID"].astype(str) == str(sid)
    return str(df[m].iloc[0]["StudentName"]) if m.any() else str(sid)

def _class_start_dt(row):
    date_str = str(row["ClassDate"]).split()[0]
    time_str = str(row["ClassStartTime"]).strip()
    parts = time_str.split(":")
    hh = int(parts[0]); mm = int(parts[1]) if len(parts) > 1 else 0
    y, mo, d = map(int, date_str.split("-"))
    return datetime(y, mo, d, hh, mm)

def is_already_present(sid, session):
    df = _load_df()
    m = (df["StudentID"].astype(str) == str(sid)) & (df["SessionID"].astype(str) == str(session))
    return m.any() and str(df[m].iloc[0]["Attendance"]).strip().lower() == "yes"

def mark_present(sid, session):
    df = _load_df()
    m = (df["StudentID"].astype(str) == str(sid)) & (df["SessionID"].astype(str) == str(session))
    arrival = "On Time"
    if m.any():
        idx = df[m].index[0]; now = datetime.now()
        try:
            cutoff = _class_start_dt(df.loc[idx]) + timedelta(minutes=LATE_THRESHOLD_MINUTES)
            arrival = "Late" if now > cutoff else "On Time"
        except Exception:
            arrival = "On Time"
        df.loc[m, "Attendance"] = "Yes"
        df.loc[m, "ArrivalStatus"] = arrival
        df.loc[m, "ScanTime"] = now.strftime("%Y-%m-%d %H:%M:%S")
        _save_df()
    return arrival

def get_present_count():
    df = _load_df()
    return int((df["Attendance"].astype(str).str.lower() == "yes").sum())

def motion_amount(frame_bgr, bg):
    small = cv2.resize(frame_bgr,
        (frame_bgr.shape[1]//MOTION_DOWNSCALE, frame_bgr.shape[0]//MOTION_DOWNSCALE))
    mask = bg.apply(small)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3,3), np.uint8))
    return int((mask > 200).sum())

# ---------------- attendance verify ----------------
def handle_face_for_student(student, feature):
    sid, name, session = student
    stored = load_face(sid)
    if stored is None:
        lcd.show(name, "Not registered"); flash(red_led, 1.0)
        print(f"[UNREGISTERED] {name} ({sid})")
        sb.push_anomaly("unregistered", f"{name} not registered", sid, session)
        return
    score = cosine(feature, stored)
    if score >= SAME_FACE_COSINE_THRESHOLD:
        owner = find_owner_of_face(feature)
        if owner is not None and str(owner) != str(sid):
            lcd.show("Anti-fraud", "Wrong QR holder"); flash(red_led, 1.5)
            print(f"[PIGGYBACK] face matches {owner}, not {sid}")
            sb.push_anomaly("piggyback", f"Face of {owner} presented {name}'s QR", sid, session)
            return
        arrival = mark_present(sid, session); present = get_present_count()
        lcd.show(name, "PRESENT - LATE" if arrival == "Late" else f"In Att: {present}")
        flash(green_led, 0.6)
        print(f"[OK] {name} ({arrival}) cos={score:.3f} total={present}")
        sb.push_attendance(sid, name, session, "OK", f"{arrival}, cos={score:.3f}")
    else:
        lcd.show("WRONG FACE", "for this QR"); flash(red_led, 1.5)
        print(f"[IMPOSTOR] {name} cos={score:.3f}")
        sb.push_anomaly("impostor", f"Wrong face for {name} cos={score:.3f}", sid, session)

# ---------------- registration from the shared camera ----------------
def do_registration(grabber, sid):
    name = student_name(sid)
    print(f"[REGISTER] capturing {name} ({sid})")
    lcd.show("Register:", name)
    samples = []
    deadline = time.time() + 25
    while len(samples) < REGISTER_SAMPLES and time.time() < deadline:
        bgr = grabber.latest()
        if bgr is None: continue
        count, feat, score = detect_face_feature(bgr)
        if count == 1 and score >= FACE_ACCEPT_SCORE:
            samples.append(feat)
            lcd.show(f"Capturing {len(samples)}/{REGISTER_SAMPLES}", name)
            print(f"  sample {len(samples)}/{REGISTER_SAMPLES} score={score:.2f}")
            time.sleep(0.35)
        elif count > 1:
            lcd.show("One person", "at a time")
    if len(samples) < max(2, REGISTER_SAMPLES // 2):
        lcd.show("Reg failed", "Try again")
        return "fail", len(samples)
    template = np.mean(samples, axis=0).astype(np.float32)
    owner = find_owner_of_face(template)
    if owner is not None and str(owner) != str(sid):
        lcd.show("Anti-fraud", "Already enrolled"); flash(red_led, 1.5)
        return "dup", owner
    save_face(sid, template)
    lcd.show(name, "Registered OK"); flash(green_led, 0.8)
    return "ok", len(samples)

def execute_command(cmd, grabber):
    action = cmd["action"]; sid = cmd.get("student_id"); cid = cmd["id"]
    print(f"[cmd {cid}] {action} {sid or ''}")
    set_command(cid, "running")
    if action == "register":
        status, info = do_registration(grabber, sid)
        if status == "fail":
            set_command(cid, "error", f"only {info} samples"); upsert_registration(sid, False, info)
        elif status == "dup":
            set_command(cid, "error", f"face already enrolled as {info}")
        else:
            upsert_registration(sid, True, info); set_command(cid, "done", f"registered ({info} samples)")
    elif action == "remove_face":
        p = face_path(sid); existed = p.exists()
        if existed: p.unlink()
        upsert_registration(sid, False, 0)
        set_command(cid, "done", "removed" if existed else "no template")
    elif action == "sync_roster":
        set_command(cid, "error", "run sync via build_roster.py on the Pi")
    else:
        set_command(cid, "error", f"unknown action {action}")
    lcd.show("CEN425 Ready", "Waiting...")

# ---------------- main ----------------
def main():
    print("Initializing camera...")
    print("✓ Supabase enabled" if sb.is_enabled() else "  Supabase off (Excel only)")
    print("✓ UI commands enabled" if sb_enabled() else "  UI commands off (no SUPABASE_SERVICE_KEY)")

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(
        main={"size": (CAM_WIDTH, CAM_HEIGHT), "format": "RGB888"}, buffer_count=4))
    cam.start()
    try:
        from libcamera import controls
        cam.set_controls({"AfMode": controls.AfModeEnum.Continuous,
                          "AfSpeed": controls.AfSpeedEnum.Fast})
        print("✓ Autofocus on")
    except Exception as e:
        print(f"  Autofocus unavailable: {e}")
    time.sleep(1.5)

    grabber = CameraGrabber(cam); grabber.start(); time.sleep(0.3)
    bg = None if USE_PIR else cv2.createBackgroundSubtractorMOG2(
        history=150, varThreshold=25, detectShadows=False)

    print("Warming up...")
    lcd.show("CEN425 starting", "Stand clear...")
    if USE_PIR:
        print(f"Using hardware PIR on GPIO{PIR_PIN}")
        time.sleep(PIR_WARMUP_S)
    else:
        n = 0; end = time.time() + 1.5
        while time.time() < end and n < MOTION_WARMUP_FRAMES:
            f = grabber.latest(0.5)
            if f is not None: motion_amount(f, bg); n += 1
            time.sleep(0.04)

    lcd.show("CEN425 Ready", "Waiting...")
    print(f"Ready. {len(list(FACES_DIR.glob('*.npy')))} faces enrolled.")

    state = "IDLE"; scan_window_until = 0.0
    pending_student = None; pending_token = None; face_wait_until = 0.0
    last_done_token, last_done_time = None, 0.0
    last_poll = 0.0

    try:
        while True:
            bgr = grabber.latest()
            if bgr is None: continue
            now = time.time()

            # ----- UI command polling (only while idle) -----
            if state == "IDLE" and sb_enabled() and now - last_poll > 3:
                last_poll = now
                cmd = poll_command()
                if cmd:
                    execute_command(cmd, grabber)
                    scan_window_until = 0.0
                    continue

            if state == "IDLE":
                if now < scan_window_until:
                    state = "WAIT_QR"; continue
                motion = pir.motion_detected if USE_PIR else (motion_amount(bgr, bg) > MOTION_AREA_THRESHOLD)
                if motion:
                    print("[PIR] motion" if USE_PIR else "[MOTION] open")
                    lcd.show("Scan your QR", "then your face")
                    scan_window_until = now + SCAN_WINDOW_S; state = "WAIT_QR"
                else:
                    time.sleep(IDLE_FRAME_INTERVAL_S)
                continue

            if state == "WAIT_QR":
                if now >= scan_window_until:
                    lcd.show("CEN425 Ready", "Waiting..."); state = "IDLE"; continue
                token = decode_qr(bgr)
                if token is None: continue
                if token == last_done_token and (now - last_done_time) < SCAN_COOLDOWN_S:
                    continue
                student = lookup_student(token)
                if student is None:
                    lcd.show("INVALID QR", "Not recognised"); flash(red_led, 0.6)
                    sb.push_attendance(None, None, None, "BAD", f"unknown {token[:16]}")
                    sb.push_anomaly("invalid_token", f"Unknown QR {token[:8]}")
                    last_done_token, last_done_time = token, now; continue
                sid, name, session = student
                if is_already_present(sid, session):
                    lcd.show(name, "Already marked"); flash(red_led, 0.5)
                    print(f"[DUP] {name}")
                    sb.push_attendance(sid, name, session, "DUP", "already marked")
                    sb.push_anomaly("duplicate", f"Duplicate: {name}", sid, session)
                    last_done_token, last_done_time = token, now; continue
                pending_student = student; pending_token = token
                face_wait_until = now + FACE_WAIT_S
                lcd.show("QR OK!", "Show your face")
                print(f"[QR] {name} — waiting for face")
                state = "WAIT_FACE"; continue

            if state == "WAIT_FACE":
                if now >= face_wait_until:
                    lcd.show("Face timeout", "Try again"); flash(red_led, 0.5)
                    last_done_token, last_done_time = pending_token, now
                    pending_student = pending_token = None
                    scan_window_until = now + SCAN_WINDOW_S; state = "WAIT_QR"; continue
                count, feature, score = detect_face_feature(bgr)
                if count == 0: continue
                if score < FACE_ACCEPT_SCORE:
                    lcd.show("Face unclear", f"score {score:.2f}"); continue
                if count > 1:
                    lcd.show("Multiple faces", "One at a time"); flash(red_led, 0.2); continue
                handle_face_for_student(pending_student, feature)
                last_done_token, last_done_time = pending_token, now
                pending_student = pending_token = None
                scan_window_until = time.time() + SCAN_WINDOW_S; state = "WAIT_QR"
                time.sleep(0.4); continue

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        grabber.stop()
        try: cam.stop()
        except Exception: pass
        green_led.off(); red_led.off()
        lcd.show("System OFF", ""); time.sleep(0.5); lcd.clear()

if __name__ == "__main__":
    main()
