"""Reset attendance + anomalies for a fresh demo run. Keeps enrolled faces."""
import os, json, urllib.request, urllib.error, pandas as pd
from config import EXCEL_FILE

def load_env():
    for line in open(os.path.join(os.path.dirname(__file__), ".env")):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1); os.environ.setdefault(k, v)
load_env()

URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

def wipe(table):
    req = urllib.request.Request(f"{URL}/rest/v1/{table}?id=gt.0", method="DELETE")
    req.add_header("apikey", KEY); req.add_header("Authorization", f"Bearer {KEY}")
    req.add_header("Prefer", "return=minimal")
    try:
        urllib.request.urlopen(req, timeout=10); print(f"  cleared Supabase {table}")
    except urllib.error.HTTPError as e:
        print(f"  {table}: HTTP {e.code} {e.read().decode()[:120]}")
    except Exception as e:
        print(f"  {table}: {e}")

if URL and KEY:
    wipe("attendance_events"); wipe("anomalies")
else:
    print("  (Supabase env not loaded — skipped cloud reset)")

df = pd.read_excel(EXCEL_FILE)
df["Attendance"] = "No"; df["ScanTime"] = ""
df.to_excel(EXCEL_FILE, index=False)
print(f"  reset {len(df)} Excel rows to 'No'")
print("Demo reset complete. Faces still enrolled.")
