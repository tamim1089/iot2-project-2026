"""
Token = HMAC-SHA256(secret, f"{student_id}-{session_id}")

HMAC is the cryptographically correct primitive for "keyed hash". Plain
SHA-256(secret || msg) is vulnerable to length-extension; HMAC is not.
Verification uses hmac.compare_digest to avoid timing attacks.
"""
import hmac
import hashlib
from config import SECRET_CODE


def generate_token(student_id, session_id, secret: str = SECRET_CODE) -> str:
    key = secret.encode("utf-8")
    msg = f"{student_id}-{session_id}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def verify_token(token: str, student_id, session_id, secret: str = SECRET_CODE) -> bool:
    expected = generate_token(student_id, session_id, secret)
    return hmac.compare_digest(token, expected)
