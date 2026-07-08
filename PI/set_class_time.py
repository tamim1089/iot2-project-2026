"""
set_class_time.py — set a session's class date/time for the demo, so the
scheduler emails its QR codes at the right moment.

Usage:
  python3 set_class_time.py S1 +6      # S1 starts 6 min from now (QRs go out in ~1 min)
  python3 set_class_time.py S1 18:30   # S1 starts today at 18:30
  python3 set_class_time.py all +6     # every session

The scheduler emails QRs EMAIL_LEAD_MINUTES (5) before start, so "+6" means
the emails fire about a minute after you run this. Keep scheduler.py running.
"""
import sys
import datetime
from pathlib import Path

import openpyxl

from config import EXCEL_FILE, EMAIL_LEAD_MINUTES


def parse_when(arg):
    now = datetime.datetime.now()
    if arg.startswith("+"):
        return now + datetime.timedelta(minutes=int(arg[1:]))
    hh, mm = arg.split(":")
    return now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    target = sys.argv[1].upper()
    when = parse_when(sys.argv[2])
    date_str = when.strftime("%Y-%m-%d")
    time_str = when.strftime("%H:%M")

    wb = openpyxl.load_workbook(EXCEL_FILE)
    ws = wb.active
    hdr = [c.value for c in ws[1]]
    ci = {h: i for i, h in enumerate(hdr)}
    sid_c, cd_c, ct_c = ci["SessionID"], ci["ClassDate"], ci["ClassStartTime"]

    sessions, n = set(), 0
    for row in ws.iter_rows(min_row=2):
        ses = str(row[sid_c].value)
        if target == "ALL" or ses == target:
            row[cd_c].value = date_str
            row[ct_c].value = time_str
            sessions.add(ses)
            n += 1
    if n == 0:
        print(f"No rows matched session '{target}'.")
        sys.exit(1)
    wb.save(EXCEL_FILE)

    sent = Path("emailed_sessions.txt")
    if sent.exists():
        keep = [l for l in sent.read_text().split("\n")
                if l and not any(l.startswith(f"{s}_") for s in sessions)]
        sent.write_text(("\n".join(keep) + "\n") if keep else "")

    send_at = when - datetime.timedelta(minutes=EMAIL_LEAD_MINUTES)
    now = datetime.datetime.now()
    print(f"Set {', '.join(sorted(sessions))} -> {date_str} {time_str}  ({n} rows updated)")
    print(f"QRs email at {send_at:%H:%M} (lead {EMAIL_LEAD_MINUTES} min).")
    if when <= now:
        print("WARNING: that start time is already past — the scheduler won't send. Pick a later time.")
    else:
        mins = (send_at - now).total_seconds() / 60
        if mins <= 0:
            print("Send window is open NOW — scheduler should email within ~30s.")
        else:
            print(f"That's ~{mins:.1f} min from now. Make sure scheduler.py is running.")


if __name__ == "__main__":
    main()
