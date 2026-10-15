# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the installed Claude Code hook command without the heavy imports."""

from __future__ import annotations

import json
import os
import shlex
import subprocess  # noqa: S404 -- Run the installed hook command as Claude Code runs it.
from typing import TYPE_CHECKING

from harness.impl.claude_code import install

if TYPE_CHECKING:
    from tests.client_test_servers import _Capture

CLIENT_TIMEOUT_SECONDS = 15
# Modules that a hook process must not import: `site` (-S), and `dataclasses`
# with `inspect`, which cost about 8 ms of CPU for each hook.
HEAVY_MODULES = frozenset(("site", "dataclasses", "inspect"))


def _imported_modules(importtime_report: bytes) -> set[str]:
    lines = importtime_report.decode().splitlines()
    return {line.rsplit("|", 1)[-1].strip() for line in lines}


def _client_environment(port: int) -> dict[str, str]:
    environment = {
        variable_name: variable_content
        for variable_name, variable_content in os.environ.items()
        if not variable_name.startswith(("KITTY_", "CLAUDE_", "BAQYLAU_"))
    }
    environment["BAQYLAU_DASHBOARD_PORT"] = str(port)
    return environment


def test_installed_command_avoids_heavy_imports(daemon: _Capture) -> None:
    """Run the installed command with the interpreter flags that it has.

    The delivery and the reply are the same as without the flags, and the
    process imports none of the heavy modules.
    """
    daemon.reply = b'{"reply":"yes"}'
    payload = json.dumps({"session_id": "session-one", "hook_event_name": "PreToolUse"}).encode()
    words = shlex.split(install.hook_command())

    completed = subprocess.run(  # noqa: S603 -- The test runs the installed client command, without a shell.
        [words[0], "-X", "importtime", *words[1:]],
        input=payload,
        capture_output=True,
        env=_client_environment(daemon.port),
        timeout=CLIENT_TIMEOUT_SECONDS,
        check=False,
    )

    assert (completed.returncode, completed.stdout) == (0, b'{"reply":"yes"}')
    assert daemon.delivery("/hooks").body == payload
    assert not HEAVY_MODULES & _imported_modules(completed.stderr)
