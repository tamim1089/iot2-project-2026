"""
CEN425 — full-pipeline verbose diagnostic.

Instruments EVERY stage and prints timing + results per frame so we can
see exactly where face detection breaks. Runs over SSH (no LCD/LED needed).

  python diagnose.py

Hold a QR + your face in front of the camera while it runs.
Paste the entire output back for analysis.
"""
import sys
import time
import traceback

print("=" * 60)
print("STAGE 0: ENVIRONMENT")
print("=" * 60)

try:
    import cv2
    print(f"  cv2.__version__       = {cv2.__version__}")
    print(f"  has FaceDetectorYN    = {hasattr(cv2, 'FaceDetectorYN')}")
    print(f"  has FaceRecognizerSF  = {hasattr(cv2, 'FaceRecognizerSF')}")
except Exception:
    traceback.print_exc(); sys.exit("cv2 import failed")

try:
    import numpy as np
    print(f"  numpy                 = {np.__version__}")
except Exception:
    traceback.print_exc(); sys.exit("numpy import failed")

try:
    from pyzbar.pyzbar import decode as zbar_decode
    print(f"  pyzbar                = OK")
except Exception:
    traceback.print_exc(); sys.exit("pyzbar import failed")

try:
    from picamera2 import Picamera2
    print(f"  picamera2             = OK")
except Exception:
    traceback.print_exc(); sys.exit("picamera2 import failed")

from config import (
    YUNET_MODEL, SFACE_MODEL, CAM_WIDTH, CAM_HEIGHT,
    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
)

print()
print("=" * 60)
print("STAGE 1: MODEL FILES")
print("=" * 60)
print(f"  YUNET_MODEL = {YUNET_MODEL}")
print(f"    exists    = {YUNET_MODEL.exists()}")
if YUNET_MODEL.exists():
    print(f"    size      = {YUNET_MODEL.stat().st_size/1024:.0f} KB")
print(f"  SFACE_MODEL = {SFACE_MODEL}")
print(f"    exists    = {SFACE_MODEL.exists()}")
if SFACE_MODEL.exists():
    print(f"    size      = {SFACE_MODEL.stat().st_size/1024/1024:.1f} MB")

if not YUNET_MODEL.exists() or not SFACE_MODEL.exists():
    sys.exit("Model file(s) missing. Run ./download_models.sh")

print()
print("=" * 60)
print("STAGE 2: LOAD MODELS")
print("=" * 60)
try:
    t = time.time()
    detector = cv2.FaceDetectorYN.create(
        str(YUNET_MODEL), "", (320, 240),
        YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
    )
    print(f"  YuNet created in {(time.time()-t)*1000:.0f} ms "
          f"(score_thresh={YUNET_SCORE_THRESHOLD})")
except Exception:
    traceback.print_exc(); sys.exit("YuNet create failed")

try:
    t = time.time()
    recognizer = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")
    print(f"  SFace created in {(time.time()-t)*1000:.0f} ms")
except Exception:
    traceback.print_exc(); sys.exit("SFace create failed")

print()
print("=" * 60)
print("STAGE 3: CAMERA")
print("=" * 60)
cam = Picamera2()
cam.configure(cam.create_video_configuration(
    main={"size": (CAM_WIDTH, CAM_HEIGHT), "format": "RGB888"}
))
cam.start()
print(f"  configured at {CAM_WIDTH}x{CAM_HEIGHT}, format RGB888")
try:
    from libcamera import controls
    cam.set_controls({
        "AfMode": controls.AfModeEnum.Continuous,
        "AfSpeed": controls.AfSpeedEnum.Fast,
    })
    print("  autofocus: continuous/fast ENABLED")
except Exception as e:
    print(f"  autofocus: UNAVAILABLE ({e})")

time.sleep(2)

# one test capture to inspect shape/dtype
test = cam.capture_array()
print(f"  capture_array shape   = {test.shape}")
print(f"  capture_array dtype   = {test.dtype}")
print(f"  channels              = {test.shape[2] if test.ndim==3 else 'N/A'}")
print(f"  pixel range           = [{test.min()}, {test.max()}]")

_clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))

print()
print("=" * 60)
print("STAGE 4: LIVE PIPELINE (20 frames, ~20s)")
print("Hold QR + face up to the camera now.")
print("=" * 60)
print(f"{'frm':>3} {'cap':>5} {'qr_ms':>6} {'qr':>20} "
      f"{'det_ms':>6} {'faces':>5} {'scores':>22} {'sface_ms':>8}")

for i in range(20):
    t0 = time.time()
    bgr = cam.capture_array()
    if bgr.ndim == 3 and bgr.shape[2] == 4:
        bgr = bgr[:, :, :3]
    t1 = time.time()

    # QR
    try:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        enhanced = _clahe.apply(gray)
        qrs = zbar_decode(enhanced) or zbar_decode(gray)
        qr_txt = qrs[0].data.decode("utf-8", errors="ignore")[:18] if qrs else "-"
    except Exception as e:
        qr_txt = f"ERR:{e}"
    t2 = time.time()

    # Face detect
    faces = None
    det_err = None
    try:
        h, w = bgr.shape[:2]
        detector.setInputSize((w, h))
        _, faces = detector.detect(bgr)
    except Exception as e:
        det_err = str(e)
    t3 = time.time()

    n = 0 if faces is None else len(faces)
    scores = [] if faces is None else [round(float(f[14]), 2) for f in faces]

    # SFace on biggest face
    sface_ms = 0.0
    if faces is not None and len(faces) > 0:
        try:
            t4 = time.time()
            biggest = max(faces, key=lambda f: f[2] * f[3])
            aligned = recognizer.alignCrop(bgr, biggest)
            _ = recognizer.feature(aligned)
            sface_ms = (time.time() - t4) * 1000
        except Exception as e:
            det_err = f"sface:{e}"

    line = (f"{i:>3} "
            f"{(t1-t0)*1000:>5.0f} "
            f"{(t2-t1)*1000:>6.0f} "
            f"{qr_txt:>20} "
            f"{(t3-t2)*1000:>6.0f} "
            f"{n:>5} "
            f"{str(scores):>22} "
            f"{sface_ms:>8.0f}")
    print(line)
    if det_err:
        print(f"      detect/sface error: {det_err}")
    time.sleep(0.7)

cam.stop()
print()
print("=" * 60)
print("INTERPRETATION")
print("=" * 60)
print("  - faces=0 every row while your face is up → detection failing")
print("    (check the printed pixel range & shape above; lighting/focus)")
print("  - faces>=1 with scores → detection WORKS; tune FACE_ACCEPT_SCORE")
print("  - qr='-' while QR held up → focus/distance/lighting on the QR")
print("  - det_ms very high (>300) → CPU bound; lower CAM resolution")
print("  - any 'error' lines → paste them, that's the bug")
