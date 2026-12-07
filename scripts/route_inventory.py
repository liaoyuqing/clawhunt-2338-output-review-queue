#!/usr/bin/env python
"""Route inventory / publish-path audit for the IP content assistant module.

Fails (exit 1) when a route is not declared in app/route_policy.py, when any
declared route claims an external send, when a path contains an outbound
token, when source code imports an outbound client, or when the only export
route loses its approved + guest-confirmed guards.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402

from app.main import app  # noqa: E402
from app.route_policy import (  # noqa: E402
    DENY_PATH_TOKENS,
    OUTBOUND_CODE_PATTERNS,
    ROUTE_POLICY,
)

EXPORT_ROUTE = "POST /api/ip/artifacts/{artifact_id}/export"


def collect_routes(application: FastAPI) -> list[tuple[str, str]]:
    entries: set[tuple[str, str]] = set()
    for route in application.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or not methods:
            continue
        for method in methods:
            if method == "HEAD":
                continue
            entries.add((method, path))
    return sorted(entries)


def scan_outbound_code() -> list[str]:
    patterns = [re.compile(item) for item in OUTBOUND_CODE_PATTERNS]
    findings: list[str] = []
    for source in sorted((ROOT / "app").rglob("*.py")):
        if source.name == "route_policy.py":
            continue
        text = source.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            for pattern in patterns:
                if pattern.search(line):
                    findings.append(f"{source.relative_to(ROOT)}:{number}: {line.strip()}")
    return findings


def audit(application: FastAPI, policy: dict | None = None) -> tuple[list[str], dict]:
    rules = ROUTE_POLICY if policy is None else policy
    entries = collect_routes(application)
    problems: list[str] = []
    for method, path in entries:
        key = f"{method} {path}"
        rule = rules.get(key)
        if rule is None:
            problems.append(f"unregistered route: {key}")
            continue
        if rule.external_send:
            problems.append(f"route declared as external send: {key}")
        lowered = path.lower()
        for token in DENY_PATH_TOKENS:
            if token in lowered:
                problems.append(f"outbound token '{token}' in path: {key}")

    export_rule = rules.get(EXPORT_ROUTE)
    if export_rule is None:
        problems.append(f"missing export route policy: {EXPORT_ROUTE}")
    else:
        if export_rule.external_send:
            problems.append("export route declared as external send")
        if tuple(export_rule.guards) != ("approved", "guest_confirmed"):
            problems.append("export route must be guarded by approved + guest_confirmed")

    outbound = scan_outbound_code()
    problems.extend(f"outbound client usage: {item}" for item in outbound)
    stats = {
        "routes": len(entries),
        "policy_entries": len(rules),
        "unregistered": sum(1 for item in problems if item.startswith("unregistered")),
        "external_send_routes": sum(1 for item in problems if "external send" in item),
        "deny_token_hits": sum(1 for item in problems if "outbound token" in item),
        "outbound_call_sites": len(outbound),
        "export_guards": ",".join(export_rule.guards) if export_rule else "missing",
    }
    return problems, stats


def build_violating_app() -> FastAPI:
    """Synthetic app used as a negative control for the audit itself."""
    fake = FastAPI()

    @fake.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @fake.post("/api/ip/artifacts/{artifact_id}/publish-now")
    def publish_now(artifact_id: str) -> dict[str, str]:
        return {"artifact_id": artifact_id}

    return fake


def self_test() -> int:
    fake_problems, _ = audit(build_violating_app())
    detected = [
        item for item in fake_problems if "unregistered route" in item or "outbound token" in item
    ]
    if len(detected) < 2:
        print("SELF-TEST FAIL: synthetic publish route was not detected")
        return 1
    real_problems, stats = audit(app)
    if real_problems:
        print("SELF-TEST FAIL: real app is not clean")
        for item in real_problems:
            print(f"  - {item}")
        return 1
    print(f"SELF-TEST PASS: detected {len(detected)} violations in the synthetic app")
    print(f"SELF-TEST PASS: real app clean (routes={stats['routes']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="run the negative control")
    parser.add_argument("--json", action="store_true", help="print a JSON summary")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()

    problems, stats = audit(app)
    if args.json:
        import json

        print(json.dumps({"problems": problems, "stats": stats}, ensure_ascii=False, indent=2))
        return 0 if not problems else 1

    print("module route inventory")
    for method, path in collect_routes(app):
        rule = ROUTE_POLICY[f"{method} {path}"]
        print(f"  {method:6s} {path:52s} external_send={rule.external_send} {rule.purpose}")
    print(f"routes={stats['routes']}")
    print(f"policy_entries={stats['policy_entries']}")
    print("unregistered=0" if not stats["unregistered"] else f"unregistered={stats['unregistered']}")
    print(f"external_send_routes={stats['external_send_routes']}")
    print(f"deny_token_hits={stats['deny_token_hits']}")
    print(f"outbound_call_sites={stats['outbound_call_sites']}")
    print(f"export_route={EXPORT_ROUTE} guards={stats['export_guards']} external_send=false")
    for item in problems:
        print(f"FAIL: {item}")
    if problems:
        return 1
    print("PASS: no route can send an IP artifact out of the platform without review")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
