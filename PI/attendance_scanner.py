"""
CEN425 Attendance Scanner — v7: TWO-STEP (QR then face).

Root cause of all prior failures (proven by diagnose.py):
  The camera cannot focus on the QR (close) and the face (further) in the
  SAME frame. When the QR is sharp the face is blurry (faces=0); when the
  face is sharp the QR is blurry (qr=-). Requiring both in one frame fails.

Solution — decouple them in time:
  STEP 1 (WAIT_QR):   decode the QR. Identify the student.
  STEP 2 (WAIT_FACE): for the next FACE_WAIT_S seconds, watch for a face.
                      The first confident face is paired with that QR.

Pairing model (unchanged, the creative bit):
  First time a student's QR is paired with a face → bind it (faces/<id>.npy).
  Later scans must match the bound face. A face already bound to someone
  else cannot enroll a new QR → blocks piggyback.

User flow at the door:
  1. Hold QR to camera  → LCD: "QR OK! Show face"
  2. Look at the camera → LCD: your name + count, green LED
"""
import logging
import sys
import threading
import time
from datetime import datetime, timedelta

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
    LATE_THRESHOLD_MINUTES,
    USE_PIR, PIR_PIN, PIR_WARMUP_S,
)
import supabase_sync as sb

logging.basicConfig(
    filename="anomalies.log", level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

FACES_DIR.mkdir(exist_ok=True)


def _load_models():
    if not YUNET_MODEL.exists() or not SFACE_MODEL.exists():
        sys.exit("Missing model files. Run ./download_models.sh")
    det = cv2.FaceDetectorYN.create(
        str(YUNET_MODEL), "", YUNET_INPUT_SIZE,
        YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD)
    rec = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")
    return det, rec

face_detector, face_recognizer = _load_models()
print(f"✓ YuNet + SFace loaded")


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
            if f is not None:
                return f
            time.sleep(0.01)
        return None
    def stop(self): self._running = False


class LCDCache:
    def __init__(self, lcd):
        self.lcd = lcd; self._current = (None, None)
    def show(self, l1, l2=""):
        t = (l1[:LCD_COLS], l2[:LCD_COLS])
        if t == self._current: return
        self.lcd.clear(); self.lcd.write_string(t[0])
        self.lcd.cursor_pos = (1, 0); self.lcd.write_string(t[1])
        self._current = t
    def clear(self):
        self.lcd.clear(); self._current = (None, None)


green_led = LED(GREEN_LED_PIN)
red_led = LED(RED_LED_PIN)
pir = MotionSensor(PIR_PIN) if USE_PIR else None
class _NullLCD:
    def clear(self): pass
    def write_string(self, s): pass
    cursor_pos = (0, 0)

try:
    _lcd = CharLCD(i2c_expander=LCD_I2C_EXPANDER, address=LCD_I2C_ADDRESS,
                   port=LCD_PORT, cols=LCD_COLS, rows=LCD_ROWS)
    print("✓ LCD ready")
except OSError as e:
    print(f"⚠ LCD unavailable ({e}) — running without display")
    _lcd = _NullLCD()
lcd = LCDCache(_lcd)
_clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))


def flash(led, s):
    led.on(); time.sleep(s); led.off()


def decode_qr(bgr):
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    for img in (_clahe.apply(gray), gray):
        qrs = zbar_decode(img)
        if qrs:
            return qrs[0].data.decode("utf-8", errors="ignore")
    return None


def detect_face_feature(bgr):
    """Returns (count, feature_or_None, best_score)."""
    h, w = bgr.shape[:2]
    face_detector.setInputSize((w, h))
    _, raw = face_detector.detect(bgr)
    if raw is None or len(raw) == 0:
        return 0, None, 0.0
    biggest = max(raw, key=lambda f: f[2] * f[3])
    score = float(biggest[14])
    aligned = face_recognizer.alignCrop(bgr, biggest)
    feat = face_recognizer.feature(aligned).copy()
    return len(raw), feat, score


def cosine(a, b):
    return face_recognizer.match(a, b, cv2.FaceRecognizerSF_FR_COSINE)


def face_path(sid): return FACES_DIR / f"{sid}.npy"
def load_face(sid):
    p = face_path(sid)
    return np.load(p) if p.exists() else None
def save_face(sid, feat): np.save(face_path(sid), feat)
def find_owner_of_face(feat):
    for npy in FACES_DIR.glob("*.npy"):
        if cosine(feat, np.load(npy)) >= SAME_FACE_COSINE_THRESHOLD:
            return npy.stem
    return None


_df_cache = None
def _load_df():
    global _df_cache
    if _df_cache is None:
        _df_cache = pd.read_excel(EXCEL_FILE)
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

def _class_start_dt(row):
    """Build a datetime from ClassDate + ClassStartTime columns."""
    date_str = str(row["ClassDate"]).split()[0]          # handles Timestamp too
    time_str = str(row["ClassStartTime"]).strip()
    parts = time_str.split(":")
    hh = int(parts[0]); mm = int(parts[1]) if len(parts) > 1 else 0
    y, mo, d = map(int, date_str.split("-"))
    return datetime(y, mo, d, hh, mm)

def is_already_present(sid, session):
    df = _load_df()
    m = (df["StudentID"].astype(str) == str(sid)) & \
        (df["SessionID"].astype(str) == str(session))
    if not m.any():
        return False
    return str(df[m].iloc[0]["Attendance"]).strip().lower() == "yes"

def mark_present(sid, session):
    """Mark the specific (student, session) row. Returns 'On Time' or 'Late'."""
    df = _load_df()
    m = (df["StudentID"].astype(str) == str(sid)) & \
        (df["SessionID"].astype(str) == str(session))
    arrival = "On Time"
    if m.any():
        idx = df[m].index[0]
        now = datetime.now()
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


def handle_face_for_student(student, feature):
    """
    VERIFY ONLY — never enrolls. Faces must be pre-registered via register.py.

      registered & match    → mark present
      registered & mismatch → impostor (wrong face for this QR)
      not registered        → tell them to see the instructor
      face belongs to someone else → piggyback block
    """
    sid, name, session = student
    stored = load_face(sid)

    # Not registered → cannot verify. No TOFU. Refer to instructor.
    if stored is None:
        lcd.show(name, "Not registered")
        flash(red_led, 1.0)
        print(f"[UNREGISTERED] {name} ({sid}) has no face template")
        logging.warning(f"Unregistered student attempted scan: {name} ({sid})")
        sb.push_anomaly("unregistered",
                        f"{name} not registered — needs enrollment",
                        sid, session)
        return

    # Registered: the presented face must match THIS student's template
    score = cosine(feature, stored)
    if score >= SAME_FACE_COSINE_THRESHOLD:
        # Extra guard: make sure this face isn't actually a different
        # registered student (catches one-face/many-QR if thresholds overlap)
        owner = find_owner_of_face(feature)
        if owner is not None and str(owner) != str(sid):
            lcd.show("Anti-fraud", "Wrong QR holder")
            flash(red_led, 1.5)
            print(f"[PIGGYBACK] face matches {owner}, not {sid}")
            logging.warning(f"Piggyback: face of {owner} used {name}'s QR")
            sb.push_anomaly("piggyback",
                            f"Face of {owner} presented {name}'s QR", sid, session)
            return

        arrival = mark_present(sid, session)
        present = get_present_count()
        if arrival == "Late":
            lcd.show(name, "PRESENT - LATE")
        else:
            lcd.show(name, f"In Att: {present}")
        flash(green_led, 0.6)
        print(f"[OK] {name} ({arrival}) cos={score:.3f} total={present}")
        sb.push_attendance(sid, name, session, "OK",
                           f"{arrival}, cos={score:.3f}")
    else:
        lcd.show("WRONG FACE", "for this QR")
        flash(red_led, 1.5)
        print(f"[IMPOSTOR] {name} cos={score:.3f}")
        logging.warning(f"Impostor for {name}: cos={score:.3f}")
        sb.push_anomaly("impostor", f"Wrong face for {name} cos={score:.3f}",
                        sid, session)


def main():
    print("Initializing camera...")
    print("✓ Supabase sync enabled" if sb.is_enabled() else "  Supabase off")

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
            if f is not None:
                motion_amount(f, bg); n += 1
            time.sleep(0.04)

    lcd.show("CEN425 Ready", "Waiting...")
    print(f"Ready. {len(list(FACES_DIR.glob('*.npy')))} faces enrolled.")

    # state machine
    state = "IDLE"            # IDLE → WAIT_QR → WAIT_FACE → IDLE
    scan_window_until = 0.0
    pending_student = None
    pending_token = None
    face_wait_until = 0.0
    last_done_token, last_done_time = None, 0.0

    try:
        while True:
            bgr = grabber.latest()
            if bgr is None:
                continue
            now = time.time()

            # ---------- IDLE: wait for motion ----------
            if state == "IDLE":
                if now < scan_window_until:
                    state = "WAIT_QR"
                    continue
                motion = pir.motion_detected if USE_PIR else (motion_amount(bgr, bg) > MOTION_AREA_THRESHOLD)
                if motion:
                    print("[PIR] motion" if USE_PIR else "[MOTION] open")
                    lcd.show("Scan your QR", "then your face")
                    scan_window_until = now + SCAN_WINDOW_S
                    state = "WAIT_QR"
                else:
                    time.sleep(IDLE_FRAME_INTERVAL_S)
                continue

            # ---------- WAIT_QR: look for a QR ----------
            if state == "WAIT_QR":
                if now >= scan_window_until:
                    lcd.show("CEN425 Ready", "Waiting...")
                    state = "IDLE"
                    continue

                token = decode_qr(bgr)
                if token is None:
                    continue  # keep scanning, no sleep

                if token == last_done_token and (now - last_done_time) < SCAN_COOLDOWN_S:
                    continue

                student = lookup_student(token)
                if student is None:
                    lcd.show("INVALID QR", "Not recognised")
                    flash(red_led, 0.6)
                    logging.warning(f"Unknown token {token[:16]}")
                    sb.push_attendance(None, None, None, "BAD", f"unknown {token[:16]}")
                    sb.push_anomaly("invalid_token", f"Unknown QR {token[:8]}")
                    last_done_token, last_done_time = token, now
                    continue

                sid, name, session = student
                if is_already_present(sid, session):
                    lcd.show(name, "Already marked")
                    flash(red_led, 0.5)
                    print(f"[DUP] {name}")
                    sb.push_attendance(sid, name, session, "DUP", "already marked")
                    sb.push_anomaly("duplicate", f"Duplicate: {name}", sid, session)
                    last_done_token, last_done_time = token, now
                    continue

                # QR good → go wait for the face
                pending_student = student
                pending_token = token
                face_wait_until = now + FACE_WAIT_S
                lcd.show("QR OK!", "Show your face")
                print(f"[QR] {name} — waiting for face ({FACE_WAIT_S:.0f}s)")
                state = "WAIT_FACE"
                continue

            # ---------- WAIT_FACE: look for a face to pair ----------
            if state == "WAIT_FACE":
                if now >= face_wait_until:
                    lcd.show("Face timeout", "Try again")
                    flash(red_led, 0.5)
                    print("[FACE] timeout")
                    last_done_token, last_done_time = pending_token, now
                    pending_student = None
                    pending_token = None
                    scan_window_until = now + SCAN_WINDOW_S
                    state = "WAIT_QR"
                    continue

                count, feature, score = detect_face_feature(bgr)
                if count == 0:
                    continue
                if score < FACE_ACCEPT_SCORE:
                    lcd.show("Face unclear", f"score {score:.2f}")
                    continue
                if count > 1:
                    lcd.show("Multiple faces", "One at a time")
                    flash(red_led, 0.2)
                    continue

                # We have a confident face → pair it with the pending QR's student
                handle_face_for_student(pending_student, feature)
                last_done_token, last_done_time = pending_token, now
                pending_student = None
                pending_token = None
                scan_window_until = time.time() + SCAN_WINDOW_S
                state = "WAIT_QR"
                time.sleep(0.4)
                continue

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
