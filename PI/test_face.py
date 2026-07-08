"""
Face detection self-test — no display needed (works over SSH).

Captures 10 frames, runs YuNet, prints the detection score for each,
and saves annotated JPGs (facetest_0.jpg ... facetest_9.jpg) you can
open in the Pi file manager or scp to your laptop.

  python test_face.py
"""
import sys
import time

import cv2
from picamera2 import Picamera2

from config import YUNET_MODEL, CAM_WIDTH, CAM_HEIGHT

print("OpenCV version :", cv2.__version__)
print("FaceDetectorYN :", "available" if hasattr(cv2, "FaceDetectorYN") else "MISSING")
if not hasattr(cv2, "FaceDetectorYN"):
    sys.exit("Your OpenCV build lacks FaceDetectorYN. Need >= 4.5.4.")
if not YUNET_MODEL.exists():
    sys.exit(f"Model missing: {YUNET_MODEL}. Run ./download_models.sh")

# score_threshold low (0.3) so we SEE every candidate and its score
detector = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (320, 240), 0.3, 0.3)

cam = Picamera2()
cam.configure(cam.create_video_configuration(
    main={"size": (CAM_WIDTH, CAM_HEIGHT), "format": "RGB888"}
))
cam.start()
try:
    from libcamera import controls
    cam.set_controls({
        "AfMode": controls.AfModeEnum.Continuous,
        "AfSpeed": controls.AfSpeedEnum.Fast,
    })
    print("autofocus: continuous")
except Exception as e:
    print("autofocus: unavailable", e)

time.sleep(2)
detector.setInputSize((CAM_WIDTH, CAM_HEIGHT))

print("\nHold your face ~40 cm from the camera. Capturing 10 frames...\n")
best_overall = 0.0
for i in range(10):
    bgr = cam.capture_array()
    if bgr.shape[2] == 4:
        bgr = bgr[:, :, :3]
    _, faces = detector.detect(bgr)
    n = 0 if faces is None else len(faces)
    scores = [] if faces is None else [round(float(f[14]), 3) for f in faces]
    if scores:
        best_overall = max(best_overall, max(scores))
    print(f"frame {i}: {n} face(s)  scores={scores}")

    if faces is not None:
        for f in faces:
            x, y, w, h = [int(v) for v in f[:4]]
            cv2.rectangle(bgr, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(bgr, f"{float(f[14]):.2f}", (x, max(0, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            for k in range(5):
                lx, ly = int(f[4 + 2 * k]), int(f[5 + 2 * k])
                cv2.circle(bgr, (lx, ly), 4, (0, 0, 255), -1)

    cv2.imwrite(f"facetest_{i}.jpg", cv2.cvtColor(bgr, cv2.COLOR_RGB2BGR))
    time.sleep(1)

cam.stop()
print(f"\nBest detection score seen: {best_overall:.3f}")
print("Saved facetest_0.jpg .. facetest_9.jpg")
print("Open them to confirm the green box lands on your face.")
if best_overall >= 0.92:
    print("→ Detection is solid. The scanner's 0.92 gate will work.")
elif best_overall >= 0.7:
    print(f"→ Detection works but peaks at {best_overall:.2f}.")
    print(f"  Lower FACE_ACCEPT_SCORE in config.py to about {best_overall-0.05:.2f}.")
else:
    print("→ Weak detection. Improve lighting, move closer, check focus in the JPGs.")
