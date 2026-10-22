# Copyright (c) 2026 Zhambyl Yermagambet
"""A test host stops itself when the process that started it ends, and not before."""

from __future__ import annotations

import os
import signal
import subprocess  # noqa: S404 -- Run a fixed parent script in a fresh Python process.
import sys
import time
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from tests.e2e.testkit.orphan_watch import stop_when_orphaned

if TYPE_CHECKING:
    from types import FrameType

WAIT_SECONDS = 20.0
QUIET_SECONDS = 0.5
POLL_SECONDS = 0.05
HOST_SECONDS = 60
READY_SUFFIX = ".ready"
STOPPED = "stopped"
ENCODING = "utf-8"
PARENT_SCRIPT = """
import multiprocessing, sys, time
from tests.test_orphan_watch import host

process = multiprocessing.get_context("spawn").Process(target=host, args=(sys.argv[1],))
process.start()
time.sleep(60)
"""


def host(marker: str) -> None:
    """Watch the parent, and write the marker when the stop signal comes."""
    signal.signal(signal.SIGTERM, partial(_write_stop, marker))
    stop_when_orphaned()
    ready = Path(f"{marker}{READY_SUFFIX}")
    ready.write_text(str(os.getpid()), encoding=ENCODING)
    time.sleep(HOST_SECONDS)


def _write_stop(marker: str, _signal_number: int, _frame: FrameType | None) -> None:
    Path(marker).write_text(STOPPED, encoding=ENCODING)
    os._exit(0)


def _wait_for(path: Path) -> bool:
    deadline = time.monotonic() + WAIT_SECONDS
    while not path.exists():
        if time.monotonic() > deadline:
            return False
        time.sleep(POLL_SECONDS)
    return True


def test_host_stops_when_its_parent_is_killed(tmp_path: Path) -> None:
    """The host keeps running while its parent lives and stops after the parent is killed."""
    marker = tmp_path / "host"
    with ExitStack() as cleanup:
        parent = subprocess.Popen((sys.executable, "-c", PARENT_SCRIPT, str(marker)))  # noqa: S603 -- Fixed test code.
        cleanup.callback(parent.wait)
        cleanup.callback(parent.kill)
        assert _wait_for(Path(f"{marker}{READY_SUFFIX}"))
        time.sleep(QUIET_SECONDS)
        assert not marker.exists()
    assert _wait_for(marker)
    assert marker.read_text(encoding=ENCODING) == STOPPED
