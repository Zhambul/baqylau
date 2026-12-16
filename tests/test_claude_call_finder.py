# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the calls of a captured program, and wrap them so that each keeps a copy of its own output."""

from __future__ import annotations

import shutil
import subprocess  # noqa: S404 -- Run the wrapped command in a real shell.
from typing import TYPE_CHECKING

import pytest

from harness.impl.claude_code import call_wraps, shell_calls
from harness.models.hooks import ShellCapture

if TYPE_CHECKING:
    from pathlib import Path

CAPTURES = (ShellCapture("adapters", frozenset(("vault",))),)
PIPED = "adapters logs -e prod 2>&1 | head -2"
# A fake CLI that prints four lines and a status line on standard error.
PROGRAM = '#!/bin/sh\nfor i in 1 2 3 4; do echo "line $i"; done\necho status >&2\n'
EXECUTABLE = 0o755
SHOWN = ("line 1\nline 2\n", 0)
COPIED_LINES = 4
SHELLS = tuple(name for name in ("bash", "zsh") if shutil.which(name))


@pytest.mark.parametrize(("command", "offsets"), [
    (PIPED, [0]),
    ("cd /tmp && X=1 timeout 60 adapters logs | grep x; adapters mr", [11, 50]),
    ('adapters vault read k; adapters "$group" read; adapters --help', []),
    ("adapters slack write C1 - <<'EOF'\nhello\nEOF", []),
    ("echo 'привет'; adapters mr", [15]),
])
def test_the_calls_that_get_a_copy(command: str, offsets: list[int]) -> None:
    """A skipped word, an expansion, an option, and a here-document get no copy; offsets count characters."""
    assert [call.offset for call in shell_calls.captured_calls(command, CAPTURES)] == offsets


@pytest.mark.parametrize("shell_name", SHELLS)
def test_the_wrap_keeps_what_the_agent_sees(shell_name: str, tmp_path: Path) -> None:
    """The pipe still gives two lines and the exit code, and the copy has all the call's output."""
    _fake_program(tmp_path)
    copy = tmp_path / "copy.out"
    calls = shell_calls.captured_calls(PIPED, CAPTURES)
    wraps = [call_wraps.CallWrap(call, str(copy)) for call in calls]

    before = _run(shell_name, PIPED, tmp_path)
    after = _run(shell_name, call_wraps.wrapped(PIPED, wraps), tmp_path)

    assert after == before == SHOWN
    assert copy.read_text(encoding="utf-8").count("line") == COPIED_LINES


def _fake_program(folder: Path) -> None:
    program = folder / "adapters"
    program.write_text(PROGRAM, encoding="utf-8")
    program.chmod(EXECUTABLE)


def _run(shell_name: str, command: str, folder: Path) -> tuple[str, int]:
    arguments = (shell_name, "-c", command)
    environment = {"PATH": f"{folder}:/usr/bin:/bin"}
    ran = subprocess.run(  # noqa: S603 -- The test runs its own fixed command in a real shell.
        arguments, capture_output=True, text=True, env=environment, check=False,
    )
    return ran.stdout, ran.returncode
