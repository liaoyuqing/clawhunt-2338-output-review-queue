from __future__ import annotations

import hashlib
import hmac
import time


class SignatureError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def sha256_hex(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def sign(secret: str, timestamp: str, body: bytes) -> str:
    message = timestamp.encode("utf-8") + b"." + body
    digest = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return "sha256=" + digest


def verify_callback_signature(
    *,
    secret: str | None,
    body: bytes,
    timestamp_header: str | None,
    signature_header: str | None,
    tolerance_seconds: int,
    now: int | None = None,
) -> None:
    if not secret:
        raise SignatureError("secret_not_configured", "callback secret is not configured")
    if not timestamp_header or not signature_header:
        raise SignatureError("missing_signature", "signature headers are required")
    if not timestamp_header.isdigit():
        raise SignatureError("malformed_timestamp", "timestamp header must be unix seconds")
    current = int(time.time()) if now is None else now
    if abs(current - int(timestamp_header)) > tolerance_seconds:
        raise SignatureError("timestamp_out_of_tolerance", "timestamp outside replay window")
    expected = sign(secret, timestamp_header, body)
    if not hmac.compare_digest(expected, signature_header):
        raise SignatureError("invalid_signature", "signature does not match raw body")
