"""
register.py — supervised face enrollment (run ONCE, instructor present).

This is the ground-truth binding of face → student. The attendance scanner
NEVER enrolls on its own anymore; it only verifies against what you register
here. That eliminates the "first scanner owns the QR" loophole.

For each student in the roster it captures REGISTER_SAMPLES good face frames,
averages them into one robust template, checks the face isn't already
registered to someone else, and saves faces/<StudentID>.npy.

Runs over SSH (text prompts). A preview JPG of each registration is saved to
register_previews/ so you can verify the right person was captured.

Controls per student:
  ENTER = capture    s = skip    r = redo this student    q = quit

  python register.py            # go through everyone not yet registered
  python register.py --all      # include already-registered (overwrite)
  python register.py 1017531    # register just one student by ID
"""
import sys
import time
import os as _os


def _load_dotenv():
    _p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".env")
    if _os.path.exists(_p):
        for _l in open(_p):
            _l = _l.strip()
            if _l and not _l.startswith("#") and "=" in _l:
                _k, _v = _l.split("=", 1); _os.environ.setdefault(_k, _v)


_load_dotenv()

import cv2
import numpy as np
import pandas as pd

from picamera2 import Picamera2
from config import (
    EXCEL_FILE, YUNET_MODEL, SFACE_MODEL, FACES_DIR,
    CAM_WIDTH, CAM_HEIGHT, YUNET_INPUT_SIZE,
    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
    FACE_ACCEPT_SCORE, SAME_FACE_COSINE_THRESHOLD,
    REGISTER_SAMPLES, REGISTER_PREVIEW_DIR,
)

if not YUNET_MODEL.exists() or not SFACE_MODEL.exists():
    sys.exit("Missing model files. Run ./download_models.sh")

FACES_DIR.mkdir(exist_ok=True)
REGISTER_PREVIEW_DIR.mkdir(exist_ok=True)

detector = cv2.FaceDetectorYN.create(
    str(YUNET_MODEL), "", YUNET_INPUT_SIZE,
    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD)
recognizer = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")


def detect_face_feature(bgr):
    h, w = bgr.shape[:2]
    detector.setInputSize((w, h))
    _, raw = detector.detect(bgr)
    if raw is None or len(raw) == 0:
        return 0, None, 0.0, None
    biggest = max(raw, key=lambda f: f[2] * f[3])
    score = float(biggest[14])
    aligned = recognizer.alignCrop(bgr, biggest)
    feat = recognizer.feature(aligned).copy()
    return len(raw), feat, score, biggest


def cosine(a, b):
    return recognizer.match(a, b, cv2.FaceRecognizerSF_FR_COSINE)


def face_path(sid):
    return FACES_DIR / f"{sid}.npy"


def already_registered_as_other(template, this_sid):
    for npy in FACES_DIR.glob("*.npy"):
        if npy.stem == str(this_sid):
            continue
        if cosine(template, np.load(npy)) >= SAME_FACE_COSINE_THRESHOLD:
            return npy.stem
    return None


def capture_template(cam, name):
    """Capture REGISTER_SAMPLES good frames, return (template, last_bgr, last_box)."""
    samples = []
    last_bgr, last_box = None, None
    print(f"  Position {name} in front of the camera, looking straight on.")
    while len(samples) < REGISTER_SAMPLES:
        bgr = cam.capture_array()
        if bgr.ndim == 3 and bgr.shape[2] == 4:
            bgr = bgr[:, :, :3]
        count, feat, score, box = detect_face_feature(bgr)
        if count == 1 and score >= FACE_ACCEPT_SCORE:
            samples.append(feat)
            last_bgr, last_box = bgr, box
            print(f"    captured {len(samples)}/{REGISTER_SAMPLES} (score {score:.2f})")
        elif count == 0:
            print("    ...no face — adjust position / lighting", end="\r")
        elif count > 1:
            print("    ...multiple faces — only the student should be in frame", end="\r")
        else:
            print(f"    ...face too unclear (score {score:.2f})", end="\r")
        time.sleep(0.25)
    template = np.mean(samples, axis=0).astype(np.float32)
    return template, last_bgr, last_box


    """Mail the student's QR code(s) right after a successful registration."""
    from pathlib import Path as _P
    try:
        from mailer import send_one
    except Exception as _e:
        print(f"    (email skipped \u2014 mailer import failed: {_e})"); return
    rows = df[df["StudentID"].astype(str) == str(sid)]
    sent = 0
    for _, r in rows.iterrows():
        email = r.get("Email"); qr = r.get("QR_File")
        if pd.isna(email) or not str(email).strip():
            print("    (no email on file \u2014 skipped)"); continue
        if pd.isna(qr) or not _P(str(qr)).exists():
            print(f"    (QR missing for session {r.get('SessionID')} \u2014 skipped)"); continue
        try:
            send_one(str(email), name, str(r["SessionID"]), str(qr))
            print(f"    \u2709 emailed QR (session {r['SessionID']}) \u2192 {email}"); sent += 1
        except Exception as _e:
            print(f"    \u2717 email failed \u2192 {email}: {_e}")
    if sent:
        print(f"    sent {sent} QR email(s).")


def main():
    args = sys.argv[1:]
    do_all = "--all" in args
    only_id = next((a for a in args if a.isdigit()), None)

    df = pd.read_excel(EXCEL_FILE)
    roster = df[["StudentID", "StudentName"]].astype(str).values.tolist()
    if only_id:
        roster = [r for r in roster if r[0] == only_id]
        if not roster:
            sys.exit(f"StudentID {only_id} not in roster.")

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

    print("\n=== CEN425 Face Registration ===")
    print("ENTER = capture   s = skip   r = redo   q = quit\n")

    registered = 0
    try:
        for sid, name in roster:
            if face_path(sid).exists() and not do_all and not only_id:
                print(f"[skip] {name} ({sid}) already registered")
                continue

            while True:
                ans = input(f"Register {name} ({sid})? [ENTER/s/r/q] ").strip().lower()
                if ans == "q":
                    print("Quitting.")
                    return
                if ans == "s":
                    print(f"  skipped {name}")
                    break

                template, last_bgr, last_box = capture_template(cam, name)

                other = already_registered_as_other(template, sid)
                if other is not None:
                    print(f"  ⚠ WARNING: this face is already registered as "
                          f"student {other}.")
                    conf = input("  Register anyway? [y/N] ").strip().lower()
                    if conf != "y":
                        print("  Not saved. Redo or skip.")
                        continue

                np.save(face_path(sid), template)

                # Save a preview JPG for verification
                if last_bgr is not None and last_box is not None:
                    x, y, w, h = [int(v) for v in last_box[:4]]
                    prev = last_bgr.copy()
                    cv2.rectangle(prev, (x, y), (x + w, y + h), (0, 255, 0), 2)
                    cv2.putText(prev, f"{name} ({sid})", (10, 28),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                    cv2.imwrite(str(REGISTER_PREVIEW_DIR / f"{sid}.jpg"),
                                cv2.cvtColor(prev, cv2.COLOR_RGB2BGR))

                print(f"  ✓ Registered {name}. "
                      f"Preview: register_previews/{sid}.jpg\n")
                registered += 1
                break
    finally:
        cam.stop()

    total = len(list(FACES_DIR.glob("*.npy")))
    print(f"\nDone. Registered {registered} this run. "
          f"{total} students have face templates total.")
    print("Verify the preview JPGs, then run the attendance scanner.")


if __name__ == "__main__":
    main()
