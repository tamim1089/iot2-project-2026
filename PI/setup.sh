#!/usr/bin/env bash
# CEN425 Attendance — one-shot setup for Pi 4 / Debian 13 (trixie)
set -euo pipefail

echo "==> Updating apt..."
sudo apt update

echo "==> Installing system packages..."
sudo apt install -y \
    python3-pip python3-venv \
    python3-picamera2 \
    python3-opencv \
    python3-numpy python3-pandas python3-pil \
    python3-gpiozero python3-lgpio \
    libzbar0 \
    i2c-tools

echo "==> Enabling I2C (you may need to reboot if it was off)..."
sudo raspi-config nonint do_i2c 0 || true

echo "==> Creating venv (with system site-packages so picamera2 is reachable)..."
python3 -m venv --system-site-packages ~/venvs/attendance
source ~/venvs/attendance/bin/activate
pip install --upgrade pip
pip install qrcode[pil] pyzbar imagehash openpyxl RPLCD smbus2

echo
echo "==> All set."
echo
echo "Next steps:"
echo "  1.  source ~/venvs/attendance/bin/activate"
echo "  2.  cp .env.example .env  &&  edit .env  (set ATTENDANCE_SECRET, SMTP creds)"
echo "  3.  set -a; source .env; set +a"
echo "  4.  i2cdetect -y 1     # find your LCD address (0x27 or 0x3F)"
echo "  5.  python qr_generator.py"
echo "  6.  python mailer.py"
echo "  7.  python attendance_scanner.py"
