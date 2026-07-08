"""
Live face-detection debug viewer.

Run THIS on the Pi's own desktop (need monitor + keyboard) — it opens a
window showing the camera feed with YuNet boxes + 5 facial landmarks
drawn on every detected face, plus the detection score and FPS counter.

Use this to verify the detector sees your face before relying on the
main scanner. Press Q or Esc to quit.

  python debug_view.py
"""
import sys
import time

import cv2
from picamera2 import Picamera2

from config import (
    YUNET_MODEL, CAM_WIDTH, CAM_HEIGHT,
    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
)

if not YUNET_MODEL.exists():
    sys.exit(f"Missing model: {YUNET_MODEL}. Run ./download_models.sh")

detector = cv2.FaceDetectorYN.create(
    str(YUNET_MODEL), "", (320, 240),
    YUNET_SCORE_THRESHOLD, YUNET_NMS_THRESHOLD,
)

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
except Exception:
    pass

time.sleep(1.5)
detector.setInputSize((CAM_WIDTH, CAM_HEIGHT))

# Colors (BGR) for the 5 landmarks
LM_COLORS = [
    (255,   0,   0),  # right eye
    (  0,   0, 255),  # left eye
    (  0, 255,   0),  # nose tip
    (255,   0, 255),  # right mouth corner
    (  0, 255, 255),  # left mouth corner
]
LM_LABELS = ["R-eye", "L-eye", "nose", "R-mouth", "L-mouth"]

print("Showing live view. Press Q or Esc to quit.")
prev_t = time.time()
fps = 0.0

try:
    while True:
        bgr = cam.capture_array()
        if bgr.shape[2] == 4:
            bgr = bgr[:, :, :3]

        _, faces = detector.detect(bgr)

        if faces is not None:
            for face in faces:
                x, y, w, h = [int(v) for v in face[:4]]
                score = float(face[14])

                # Bounding box
                cv2.rectangle(bgr, (x, y), (x + w, y + h), (0, 255, 0), 2)

                # Score label
                cv2.putText(
                    bgr, f"face {score:.2f}",
                    (x, max(0, y - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2,
                )

                # 5 landmarks
                for i in range(5):
                    lx, ly = int(face[4 + 2 * i]), int(face[5 + 2 * i])
                    cv2.circle(bgr, (lx, ly), 4, LM_COLORS[i], -1)

        # FPS overlay
        now = time.time()
        fps = 0.9 * fps + 0.1 * (1.0 / max(1e-3, now - prev_t))
        prev_t = now
        cv2.putText(
            bgr, f"FPS: {fps:.1f}", (10, 28),
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2,
        )
        cv2.putText(
            bgr,
            f"score thresh: {YUNET_SCORE_THRESHOLD}    Q/Esc to quit",
            (10, CAM_HEIGHT - 14),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
        )

        cv2.imshow("CEN425 face detector", bgr)
        k = cv2.waitKey(1) & 0xFF
        if k in (ord("q"), 27):
            break
finally:
    cam.stop()
    cv2.destroyAllWindows()
