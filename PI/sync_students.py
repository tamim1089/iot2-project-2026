"""
One-shot helper to copy your Excel roster into Supabase's students table.
Run this after generating QR codes so the dashboard has names + emails to show.

  python sync_students.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

import pandas as pd

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
EXCEL = os.environ.get("EXCEL_FILE", "CEN425_Attendance.xlsx")

if not (SUPABASE_URL and SUPABASE_KEY):
    sys.exit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY before running.")

df = pd.read_excel(EXCEL)
rows = []
for _, r in df.iterrows():
    rows.append({
        "id": str(r["StudentID"]).strip(),
        "name": str(r["StudentName"]).strip(),
        "email": str(r.get("Email", "")).strip() or None,
        "session_id": str(r.get("SessionID", "")).strip() or None,
    })

url = f"{SUPABASE_URL}/rest/v1/students"
req = urllib.request.Request(
    url,
    data=json.dumps(rows).encode("utf-8"),
    method="POST",
    headers={
        "Content-Type": "application/json",
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    },
)
try:
    with urllib.request.urlopen(req, timeout=20) as resp:
        print(f"OK ({resp.status}). Synced {len(rows)} students.")
except urllib.error.HTTPError as e:
    print(f"FAILED HTTP {e.code}: {e.read().decode('utf-8', errors='ignore')}")
