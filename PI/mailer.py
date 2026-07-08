"""
Email each student their QR code as an attachment.
Uses Gmail SMTP with an "App Password" (set SMTP_USER and SMTP_PASS env vars).

Usage:
  python mailer.py                # mail everyone with a QR_File set
  python mailer.py SESSION_NAME   # mail only rows whose SessionID matches
"""
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

import pandas as pd

from config import (EXCEL_FILE, SMTP_HOST, SMTP_PORT, SMTP_USER,
                    SMTP_PASS, SENDER_NAME)


def send_one(to_addr: str, name: str, session_id: str, qr_path: str):
    msg = EmailMessage()
    msg["Subject"] = f"CEN425 Attendance QR — Session {session_id}"
    msg["From"] = f"{SENDER_NAME} <{SMTP_USER}>"
    msg["To"] = to_addr
    msg.set_content(
        f"Hi {name},\n\n"
        f"Attached is your personal QR code for session {session_id}.\n"
        f"Present it at the scanner within 15 minutes of class start.\n\n"
        f"This token is tied to your student ID — do NOT share it.\n\n"
        f"— CEN425 Attendance System"
    )

    with open(qr_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="image", subtype="png",
            filename=Path(qr_path).name,
        )

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as s:
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)


def email_all(session_filter: str | None = None):
    if not SMTP_USER or not SMTP_PASS:
        raise SystemExit("SMTP_USER / SMTP_PASS env vars not set. See .env.example.")

    df = pd.read_excel(EXCEL_FILE)
    if session_filter:
        df = df[df["SessionID"].astype(str) == session_filter]

    sent = failed = 0
    for _, row in df.iterrows():
        email = row.get("Email")
        qr = row.get("QR_File")
        if pd.isna(email) or not str(email).strip():
            print(f"  skip {row['StudentID']} — no email")
            continue
        if pd.isna(qr) or not Path(str(qr)).exists():
            print(f"  skip {row['StudentID']} — QR not generated")
            continue
        try:
            send_one(str(email), str(row["StudentName"]),
                     str(row["SessionID"]), str(qr))
            print(f"  ✓ sent → {email}")
            sent += 1
        except Exception as e:
            print(f"  ✗ failed → {email}: {e}")
            failed += 1

    print(f"\nDone. Sent: {sent}, Failed: {failed}")


if __name__ == "__main__":
    session = sys.argv[1] if len(sys.argv) > 1 else None
    email_all(session)
