"""Reset Attendance column to 'No' and clear ScanTime.

Usage:
    python reset_attendance.py                # reset everyone
    python reset_attendance.py 2026-06-03     # reset only one session
"""
import sys
import pandas as pd
from config import EXCEL_FILE

df = pd.read_excel(EXCEL_FILE)

if len(sys.argv) > 1:
    session = sys.argv[1]
    mask = df["SessionID"].astype(str) == session
    if not mask.any():
        sys.exit(f"No rows with SessionID == {session!r}")
    df.loc[mask, "Attendance"] = "No"
    df.loc[mask, "ScanTime"] = ""
    print(f"Reset {mask.sum()} rows for session {session}.")
else:
    df["Attendance"] = "No"
    df["ScanTime"] = ""
    print(f"Reset all {len(df)} rows.")

df.to_excel(EXCEL_FILE, index=False)
print(df[["StudentID", "StudentName", "SessionID", "Attendance"]].to_string())
