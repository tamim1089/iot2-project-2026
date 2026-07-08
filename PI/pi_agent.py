"""
pi_agent.py — the bridge between the web console and the Pi camera.

The browser cannot touch the Pi's camera, so the teacher console writes
COMMANDS into Supabase and this agent (running on the Pi) executes them
against the real hardware, then syncs status back.

Commands handled (public.commands table):
  - register      : capture & store the student's face template (camera)
  - remove_face   : delete faces/<id>.npy
  - sync_roster   : pull students + sessions from Supabase into the Excel

It also keeps public.registrations in sync with what's actually on disk.

Run alongside the scanner:
  python pi_agent.py

Requires the same .env as the scanner (SUPABASE_URL + SUPABASE_SERVICE_KEY).
Uses only the stdlib + numpy/opencv/picamera2 already installed.
"""
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

# --- resolve Supabase creds from env (service role key) ---------------
SB_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SB_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
POLL_SECONDS = 3

from config import FACES_DIR, EXCEL_FILE, REGISTER_SAMPLES
FACES_DIR.mkdir(exist_ok=True)


def _req(method, path, body=None, params=""):
    url = f"{SB_URL}/rest/v1/{path}{params}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("apikey", SB_KEY)
    req.add_header("Authorization", f"Bearer {SB_KEY}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Prefer", "return=representation")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            txt = r.read().decode()
            return json.loads(txt) if txt else []
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code}: {e.read().decode()[:200]}")
        return None
    except Exception as e:
        print(f"  request error: {e}")
        return None


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# --- camera-based registration (reuses the same models as the scanner) ---
def capture_template(num_samples=None):
    """Capture and average face embeddings. Returns (template, count) or (None,0)."""
    import cv2
    from picamera2 import Picamera2
    from config import (
        YUNET_MODEL, SFACE_MODEL, CAM_WIDTH, CAM_HEIGHT,
        YUNET_INPUT_SIZE, YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
        FACE_ACCEPT_SCORE,
    )
    n_target = num_samples or REGISTER_SAMPLES
    detector = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", YUNET_INPUT_SIZE,
                                         YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD)
    recognizer = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(
        main={"size": (CAM_WIDTH, CAM_HEIGHT), "format": "RGB888"}))
    cam.start()
    try:
        from libcamera import controls
        cam.set_controls({"AfMode": controls.AfModeEnum.Continuous,
                          "AfSpeed": controls.AfSpeedEnum.Fast})
    except Exception:
        pass
    time.sleep(2)

    samples = []
    deadline = time.time() + 25      # give the student up to 25s
    while len(samples) < n_target and time.time() < deadline:
        bgr = cam.capture_array()
        if bgr.ndim == 3 and bgr.shape[2] == 4:
            bgr = bgr[:, :, :3]
        h, w = bgr.shape[:2]
        detector.setInputSize((w, h))
        _, faces = detector.detect(bgr)
        if faces is not None and len(faces) == 1 and float(faces[0][14]) >= FACE_ACCEPT_SCORE:
            aligned = recognizer.alignCrop(bgr, faces[0])
            samples.append(recognizer.feature(aligned).copy())
            print(f"    sample {len(samples)}/{n_target}")
        time.sleep(0.25)
    cam.stop()

    if len(samples) < max(2, n_target // 2):
        return None, len(samples)
    return np.mean(samples, axis=0).astype(np.float32), len(samples)


# --- roster sync: Supabase students/sessions -> Excel -----------------
def sync_roster():
    import hmac, hashlib, pandas as pd
    secret = os.environ.get("ATTENDANCE_SECRET", "CHANGE-ME-IN-ENV")
    students = _req("GET", "students", params="?select=*&order=name")
    sessions = _req("GET", "sessions", params="?select=*&order=class_date")
    if students is None or sessions is None:
        return "could not fetch roster"
    qr_dir = Path("qrcodes"); qr_dir.mkdir(exist_ok=True)
    try:
        import qrcode
    except Exception:
        qrcode = None
    rows = []
    for ses in sessions:
        for s in students:
            sid, code = s["student_id"], ses["session_code"]
            tok = hmac.new(secret.encode(), f"{sid}-{code}".encode(), hashlib.sha256).hexdigest()
            if qrcode:
                qrcode.make(tok).save(qr_dir / f"{sid}_{code}.png")
            rows.append({
                "StudentID": sid, "StudentName": s["name"], "Email": s.get("email") or "",
                "CourseID": s.get("course_id", "CEN425"), "SessionID": code,
                "ClassDate": ses["class_date"], "ClassStartTime": ses["start_time"],
                "Token": tok, "QR_File": f"qrcodes/{sid}_{code}.png",
                "Attendance": "No", "ArrivalStatus": "", "ScanTime": "", "Notes": "",
            })
    pd.DataFrame(rows).to_excel(EXCEL_FILE, index=False)
    return f"synced {len(students)} students x {len(sessions)} sessions = {len(rows)} rows"


def upsert_registration(student_id, registered, count):
    _req("POST", "registrations",
         body={"student_id": student_id, "registered": registered,
               "sample_count": count,
               "registered_at": now_iso() if registered else None},
         params="?on_conflict=student_id")


def set_command(cmd_id, status, result=""):
    _req("PATCH", "commands",
         body={"status": status, "result": result, "updated_at": now_iso()},
         params=f"?id=eq.{cmd_id}")


def handle(cmd):
    action = cmd["action"]; sid = cmd.get("student_id"); cid = cmd["id"]
    print(f"[cmd {cid}] {action} {sid or ''}")
    set_command(cid, "running")

    if action == "register":
        template, count = capture_template()
        if template is None:
            set_command(cid, "error", f"only {count} samples captured")
            upsert_registration(sid, False, count)
            return
        np.save(FACES_DIR / f"{sid}.npy", template)
        upsert_registration(sid, True, count)
        set_command(cid, "done", f"registered with {count} samples")

    elif action == "remove_face":
        p = FACES_DIR / f"{sid}.npy"
        existed = p.exists()
        if existed:
            p.unlink()
        upsert_registration(sid, False, 0)
        set_command(cid, "done", "face removed" if existed else "no template on disk")

    elif action == "sync_roster":
        msg = sync_roster()
        set_command(cid, "done", msg)

    else:
        set_command(cid, "error", f"unknown action {action}")


def main():
    if not SB_URL or not SB_KEY:
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY in your .env first.")
    print(f"Pi agent online. Polling {SB_URL} every {POLL_SECONDS}s. Ctrl+C to stop.")
    while True:
        try:
            pending = _req("GET", "commands",
                           params="?status=eq.pending&order=created_at.asc&limit=1")
            if pending:
                handle(pending[0])
            else:
                time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            print("\nStopping agent.")
            break
        except Exception as e:
            print(f"agent loop error: {e}")
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
