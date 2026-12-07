from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "route_inventory.py"


def run_script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        timeout=120,
    )


def test_route_inventory_confirms_no_unreviewed_send_path():
    result = run_script()
    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout
    assert "unregistered=0" in output
    assert "external_send_routes=0" in output
    assert "deny_token_hits=0" in output
    assert "outbound_call_sites=0" in output
    assert "guards=approved,guest_confirmed" in output
    assert "PASS: no route can send an IP artifact out of the platform without review" in output


def test_route_inventory_self_test_detects_synthetic_publish_route():
    result = run_script("--self-test")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SELF-TEST PASS: detected" in result.stdout
    assert "SELF-TEST PASS: real app clean" in result.stdout
