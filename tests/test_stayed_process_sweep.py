# Copyright (c) 2026 Zhambyl Yermagambet
"""A process that stayed in a test directory is killed at the end of a worker.

The OpenCode2 beta (0.0.0-beta-19242) sometimes stays after its Kitty tab
closed, and then it ignores SIGHUP and SIGTERM. Two of them ran for 1 and 10
hours with their servers after e2e runs.
"""

from __future__ import annotations

import signal
import subprocess  # noqa: S404 -- Run a fixed command in a private directory.
import sys
from typing import TYPE_CHECKING

import pytest

from tests.e2e.testkit.orphan_watch import kill_processes_in

if TYPE_CHECKING:
    from pathlib import Path

WAIT_SECONDS = 20
IGNORES_SIGTERM = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"


def test_a_process_that_ignores_sigterm_is_killed(tmp_path: Path) -> None:
    """A process that works in a test directory ends, and the sweep warns about it."""
    with subprocess.Popen((sys.executable, "-c", IGNORES_SIGTERM), cwd=tmp_path) as stubborn:  # noqa: S603 -- A fixed command.
        with pytest.warns(UserWarning, match="stayed in a test directory"):
            killed = kill_processes_in(tmp_path)

        assert stubborn.wait(WAIT_SECONDS) == -signal.SIGKILL
    assert len(killed) == 1
