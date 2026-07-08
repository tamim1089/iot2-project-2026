"""Wipe all stored face bindings — students will re-enroll on next scan."""
from pathlib import Path
from config import FACES_DIR

n = 0
for f in FACES_DIR.glob("*.npy"):
    f.unlink()
    n += 1
print(f"Removed {n} face binding(s) from {FACES_DIR}")
