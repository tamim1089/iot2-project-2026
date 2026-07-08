#!/usr/bin/env bash
# CEN425 Attendance — single-command launcher
set -euo pipefail

# Stop pipewire so it releases the camera (Debian Trixie issue)
systemctl --user stop wireplumber pipewire pipewire.socket pipewire-pulse pipewire-pulse.socket 2>/dev/null || true
sleep 1

cd "$(dirname "$0")"
source ~/venvs/attendance/bin/activate

# Load secrets if .env exists
set -a
[ -f .env ] && source .env
set +a

python attendance_scanner.py
