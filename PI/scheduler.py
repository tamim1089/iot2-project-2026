"""
scheduler.py — emails each session's QR codes EMAIL_LEAD_MINUTES (5) before
class start, automatically. Leave it running in the background.

It reads ClassDate + ClassStartTime from the Excel, computes send time =
start - 5 min, and when that moment arrives it sends QRs to every student in
that session (once). A record in emailed_sessions.txt prevents re-sending.

  python scheduler.py
"""
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from config import EXCEL_FILE, EMAIL_LEAD_MINUTES
from mailer import email_all

SENT_FILE = Path("emailed_sessions.txt")


def load_sent():
    if SENT_FILE.exists():
        return set(SENT_FILE.read_text().split())
    return set()


def mark_sent(key):
    with open(SENT_FILE, "a") as f:
        f.write(key + "\n")


def class_start_dt(date_val, time_val):
    date_str = str(date_val).split()[0]
    time_str = str(time_val).strip()
    parts = time_str.split(":")
    hh = int(parts[0]); mm = int(parts[1]) if len(parts) > 1 else 0
    y, mo, d = map(int, date_str.split("-"))
    return datetime(y, mo, d, hh, mm)


def main():
    print(f"Scheduler running. QRs go out {EMAIL_LEAD_MINUTES} min before each class.")
    print("Checking every 30s. Ctrl+C to stop.\n")
    while True:
        try:
            df = pd.read_excel(EXCEL_FILE)
            sent = load_sent()
            now = datetime.now()

            sessions = df[["SessionID", "ClassDate", "ClassStartTime"]].drop_duplicates()
            for _, s in sessions.iterrows():
                ses = str(s["SessionID"])
                key = f"{ses}_{str(s['ClassDate']).split()[0]}"
                if key in sent:
                    continue
                try:
                    start = class_start_dt(s["ClassDate"], s["ClassStartTime"])
                except Exception:
                    continue
                send_time = start - timedelta(minutes=EMAIL_LEAD_MINUTES)
                if send_time <= now < start:
                    print(f"[{now:%H:%M:%S}] Session {ses} starts {start:%H:%M} "
                          f"— sending QR codes now")
                    email_all(ses)
                    mark_sent(key)
                    print(f"[{now:%H:%M:%S}] Done; recorded {key}\n")
        except Exception as e:
            print(f"scheduler error: {e}")
        time.sleep(30)


if __name__ == "__main__":
    main()
