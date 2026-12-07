from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import text

from app.db import get_engine
from app.security import sign

CALLBACK_SECRET = "demo-hmac-secret-for-tests"


def db_scalar(sql: str, params: dict[str, Any] | None = None) -> Any:
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params or {}).scalar()


def signed_callback(
    payload: dict[str, Any],
    *,
    secret: str = CALLBACK_SECRET,
    timestamp: int | None = None,
) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()) if timestamp is None else timestamp)
    return body, {
        "X-IP-Signature": sign(secret, ts, body),
        "X-IP-Timestamp": ts,
        "Content-Type": "application/json",
    }


def post_callback(client, payload: dict[str, Any], *, secret: str = CALLBACK_SECRET, timestamp: int | None = None):
    body, headers = signed_callback(payload, secret=secret, timestamp=timestamp)
    return client.post("/api/ip/review-callbacks", content=body, headers=headers)
