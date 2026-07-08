#!/usr/bin/env bash
# Unified launcher: loads .env, frees the camera, starts scheduler + scanner.
cd "$(dirname "$0")"
set -a; [ -f .env ] && source .env; set +a
systemctl --user stop wireplumber pipewire pipewire.socket pipewire-pulse pipewire-pulse.socket 2>/dev/null

# start the QR email scheduler in the background (if not already running)
if ! pgrep -f scheduler.py > /dev/null; then
    nohup python scheduler.py > scheduler.log 2>&1 &
    echo "✓ scheduler started (log: scheduler.log)"
else
    echo "✓ scheduler already running"
fi

exec python pi_service.py
