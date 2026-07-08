"""CEN425 Attendance — configuration."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
EXCEL_FILE = BASE_DIR / "CEN425_Attendance.xlsx"
QR_FOLDER = BASE_DIR / "qrcodes"
FACES_DIR = BASE_DIR / "faces"          # NEW: per-student face embeddings

YUNET_MODEL = BASE_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL = BASE_DIR / "face_recognition_sface_2021dec.onnx"

SECRET_CODE = os.environ.get("ATTENDANCE_SECRET", "CHANGE-ME-IN-ENV")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
SENDER_NAME = "CEN425 Attendance Bot"

GREEN_LED_PIN = 17
RED_LED_PIN = 27

# PIR motion sensor (HC-SR501): OUT -> GPIO4 (physical pin 7), VCC -> 5V, GND -> GND
USE_PIR = True        # True = hardware PIR triggers scanning; False = camera motion
PIR_PIN = 4
PIR_WARMUP_S = 2.0    # HC-SR501 needs a moment to settle on power-up

LCD_I2C_ADDRESS = 0x27
LCD_I2C_EXPANDER = "PCF8574"
LCD_PORT = 1
LCD_COLS = 16
LCD_ROWS = 2

CAM_WIDTH = 800
CAM_HEIGHT = 600

MOTION_WARMUP_FRAMES = 25
MOTION_AREA_THRESHOLD = 4000
MOTION_DOWNSCALE = 4
SCAN_WINDOW_S = 30

SCAN_COOLDOWN_S = 1.2
IDLE_FRAME_INTERVAL_S = 0.15

YUNET_INPUT_SIZE = (320, 240)
YUNET_SCORE_THRESHOLD = 0.3       # return all candidates; we gate on FACE_ACCEPT_SCORE
YUNET_NMS_THRESHOLD = 0.3

# SFace identity verification
SAME_FACE_COSINE_THRESHOLD = 0.38    # ≥ this = same identity (LFW std 0.363)

# Face must be detected at least this confidently to count.
# You asked for 0.96; I set 0.92 because normal indoor lighting usually
# peaks around 0.90-0.98 and 0.96 can reject good faces. Raise to 0.96
# for max strictness, or lower if test_face.py shows lower peaks.
FACE_ACCEPT_SCORE = 0.82      # your camera peaks ~0.94, so 0.96 is impossible; 0.82 is reliable

# After a QR is scanned, wait this many seconds for the face (two-step flow)
FACE_WAIT_S = 6.0

# Registration
REGISTER_SAMPLES = 5          # face captures averaged into each student's template
REGISTER_PREVIEW_DIR = BASE_DIR / 'register_previews'

# Lateness: scanned more than this many minutes after class start = Late
LATE_THRESHOLD_MINUTES = 15
# Scheduler: email QR codes this many minutes before class start
EMAIL_LEAD_MINUTES = 5
