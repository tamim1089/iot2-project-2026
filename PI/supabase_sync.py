"""
supabase_sync.py — pushes attendance + anomalies from the Pi to Supabase.

Background, non-blocking queue (a slow network never stalls the scanner).
Stdlib only (urllib). Uses the SERVICE ROLE key so it bypasses RLS.
Matches the console schema: attendance_events + anomalies.
"""
import json
import os
import queue
import threading
import urllib.request
import urllib.error

SB_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SB_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

_q = queue.Queue()
_started = False


def is_enabled():
    return bool(SB_URL and SB_KEY)


def _post(table, row):
    url = f"{SB_URL}/rest/v1/{table}"
    req = urllib.request.Request(url, data=json.dumps(row).encode(), method="POST")
    req.add_header("apikey", SB_KEY)
    req.add_header("Authorization", f"Bearer {SB_KEY}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Prefer", "return=minimal")
    try:
        urllib.request.urlopen(req, timeout=8)
    except urllib.error.HTTPError as e:
        print(f"  [sync] HTTP {e.code}: {e.read().decode()[:160]}")
    except Exception as e:
        print(f"  [sync] {e}")


def _worker():
    while True:
        table, row = _q.get()
        if is_enabled():
            _post(table, row)
        _q.task_done()


def _ensure():
    global _started
    if not _started and is_enabled():
        threading.Thread(target=_worker, daemon=True).start()
        _started = True


def push_attendance(student_id, name, session_code, status, detail=""):
    _ensure()
    if not is_enabled():
        return
    arrival = None
    d = (detail or "")
    if "Late" in d:
        arrival = "Late"
    elif "On Time" in d:
        arrival = "On Time"
    _q.put(("attendance_events", {
        "student_id": student_id, "student_name": name,
        "session_code": session_code, "status": status,
        "arrival_status": arrival, "detail": detail,
    }))


def push_anomaly(kind, message, student_id=None, session_code=None):
    _ensure()
    if not is_enabled():
        return
    _q.put(("anomalies", {
        "kind": kind, "message": message,
        "student_id": student_id, "session_code": session_code,
    }))
