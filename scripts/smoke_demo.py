#!/usr/bin/env python
"""End-to-end smoke demo: pipeline -> L1 review items -> callback -> adoption.

Run it against a disposable database after `alembic upgrade head`:
    python scripts/smoke_demo.py
It prints the real JSON returned by the API and never sends content outside.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.security import sign  # noqa: E402

SECRET = os.environ.get("IP_REVIEW_CALLBACK_SECRET", "")


def signed(payload: dict) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    return body, {
        "X-IP-Signature": sign(SECRET, ts, body),
        "X-IP-Timestamp": ts,
        "Content-Type": "application/json",
    }


def main() -> int:
    if not SECRET:
        print("IP_REVIEW_CALLBACK_SECRET is not set")
        return 2
    with TestClient(app) as client:
        project = client.post(
            "/api/ip/projects",
            json={"name": "会员空间内容实验项目（虚构）", "guest_display_name": "林示例"},
        ).json()
        run_response = client.post(
            f"/api/ip/projects/{project['id']}/pipeline-runs",
            json={"prompt_version": "pv-smoke-001"},
        )
        print("pipeline_status_code:", run_response.status_code)
        run = run_response.json()
        summary = {
            "run_status": run["status"],
            "artifact_count": run["artifact_count"],
            "review_item_count": run["review_item_count"],
            "steps": run["steps"],
            "review_items": [
                {
                    "artifact_type": item["artifact_type"],
                    "level": item["level"],
                    "artifact_version": item["artifact_version"],
                    "sensitive_flag_count": item["sensitive_flag_count"],
                    "prompt_version": item["prompt_version"],
                    "status": item["status"],
                }
                for item in run["review_items"]
            ],
            "artifacts": [
                {
                    "artifact_type": item["artifact_type"],
                    "version": item["version"],
                    "review_status": item["review_status"],
                    "review_item_id_present": item["review_item_id"] is not None,
                }
                for item in run["artifacts"]
            ],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))

        item = run["review_items"][0]
        payload = {
            "review_item_id": item["id"],
            "event_id": "evt-smoke-001",
            "decision": "approved",
            "comment": "内容符合复核要求",
        }
        body, headers = signed(payload)
        bad_headers = dict(headers)
        bad_headers["X-IP-Signature"] = sign("wrong-secret", headers["X-IP-Timestamp"], body)
        bad = client.post("/api/ip/review-callbacks", content=body, headers=bad_headers)
        print("bad_signature_status:", bad.status_code, bad.json())

        first = client.post("/api/ip/review-callbacks", content=body, headers=headers)
        print("callback_status:", first.status_code, json.dumps(first.json(), ensure_ascii=False))

        duplicate = client.post("/api/ip/review-callbacks", content=body, headers=headers)
        print("duplicate_callback_status:", duplicate.status_code, json.dumps(duplicate.json(), ensure_ascii=False))

        rates = client.get(f"/api/ip/adoption-rates?project_id={project['id']}")
        print("adoption_rates_status:", rates.status_code)
        print(json.dumps(rates.json(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
