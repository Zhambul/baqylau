# Copyright (c) 2026 Zhambyl Yermagambet
"""Wait for a Codex usage answer that comes after the credit-detail fallback."""

import stat
import sys
from pathlib import Path

from harness.impl.codex import usage as codex_usage
from harness.models.runtime import HarnessRuntimeConfig

# Codex 0.156 waits 5 s for a credit detail, then answers with its fallback.
# The answer came about 7.5 s after the request in the Codex log.
FAKE_APP_SERVER = """\
import json, sys, time
sys.stdin.readline()
print(json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}), flush=True)
sys.stdin.readline()
time.sleep(7.0)
print(json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"rateLimits": {
    "limitId": "codex", "planType": "prolite",
    "primary": {"usedPercent": 57, "windowDurationMins": 10080, "resetsAt": 1789817435},
    "secondary": None}}}), flush=True)
"""


def test_probe_waits_for_codex_fallback_answer(tmp_path: Path) -> None:
    """Read the limits that Codex sends after its own 5 s wait.

    Before, the probe stopped the app server after 6 s, so the dashboard
    showed no Codex limits, and a new app server started every 33 s.
    """
    server = tmp_path / "server.py"
    server.write_text(FAKE_APP_SERVER, encoding="utf-8")
    executable = tmp_path / "codex"
    executable.write_text(f"#!/bin/sh\nexec {sys.executable} -I {server}\n", encoding="utf-8")
    executable.chmod(executable.stat().st_mode | stat.S_IEXEC)

    result = codex_usage.request_rate_limits(HarnessRuntimeConfig(str(executable), tmp_path))

    assert result.failure is None
    assert result.response is not None
