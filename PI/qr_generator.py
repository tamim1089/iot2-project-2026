"""
Read the attendance Excel sheet, generate a unique HMAC token per
(StudentID, SessionID), render a QR PNG, and write Token + QR_File + Attendance
columns back into the sheet.

Required columns in the Excel: StudentID, StudentName, Email, SessionID
Optional: SessionDate
"""
import pandas as pd
import qrcode

from config import EXCEL_FILE, QR_FOLDER
from crypto_utils import generate_token

REQUIRED = ["StudentID", "StudentName", "Email", "SessionID"]


def generate_qr_codes():
    QR_FOLDER.mkdir(exist_ok=True)
    df = pd.read_excel(EXCEL_FILE)

    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(
            f"Excel is missing required columns: {missing}\n"
            f"Required: {REQUIRED}"
        )

    for col in ("Token", "QR_File", "Attendance", "ScanTime"):
        if col not in df.columns:
            df[col] = ""

    for idx, row in df.iterrows():
        sid = str(row["StudentID"]).strip()
        ssid = str(row["SessionID"]).strip()

        token = generate_token(sid, ssid)
        qr_path = QR_FOLDER / f"{sid}_{ssid}.png"

        img = qrcode.make(token)
        img.save(qr_path)

        df.at[idx, "Token"] = token
        df.at[idx, "QR_File"] = str(qr_path)
        if not str(df.at[idx, "Attendance"]).strip():
            df.at[idx, "Attendance"] = "No"

    df.to_excel(EXCEL_FILE, index=False)
    print(f"✓ Generated {len(df)} QR codes in {QR_FOLDER}")
    print(f"✓ Excel updated: {EXCEL_FILE}")


if __name__ == "__main__":
    generate_qr_codes()
