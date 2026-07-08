#!/usr/bin/env bash
# One-shot: fetch the face detection + face matching models.
# Run from ~/cen425_attendance/
set -euo pipefail
cd "$(dirname "$0")"

YUNET=face_detection_yunet_2023mar.onnx
SFACE=face_recognition_sface_2021dec.onnx
BASE=https://github.com/opencv/opencv_zoo/raw/main/models

if [ ! -f "$YUNET" ]; then
  echo "Downloading YuNet (face detection)..."
  wget -q --show-progress "$BASE/face_detection_yunet/$YUNET"
fi

if [ ! -f "$SFACE" ]; then
  echo "Downloading SFace (identity matching)..."
  wget -q --show-progress "$BASE/face_recognition_sface/$SFACE"
fi

echo
echo "Model files:"
ls -lh "$YUNET" "$SFACE"
