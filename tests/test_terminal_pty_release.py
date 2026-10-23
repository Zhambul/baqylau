# Copyright (c) 2026 Zhambyl Yermagambet
"""Release the PTY descriptors and the process group of a PTY window."""

from __future__ import annotations

import os
import sys
from contextlib import closing
from pathlib import Path

from terminal.impl.pty.plugin import pty_plugin
from terminal.impl.pty.registry import PtyWindows
from terminal.models.tabs import TabCloseRequest, TabOpenRequest
from tests import terminal_pty_fixture as pty_fixture, terminal_pty_waits as pty_waits

pytest_plugins = ("tests.terminal_pty_fixture",)
DESCRIPTORS = Path("/dev/fd")


def test_refused_launch_keeps_no_descriptor() -> None:
    """A command that the system refuses fails the tab open, and both PTY descriptors are closed.

    Threads that earlier tests left in this worker can open and close other
    files at the same time, so the test compares only the terminal descriptors.
    """
    plugin = pty_plugin(PtyWindows())
    before = _terminal_descriptors()

    with closing(plugin):
        opened = plugin.tabs.open_tab(TabOpenRequest(pty_fixture.TEST_WORKING_DIRECTORY, ("/bin/echo", "a\x00b"), ""))

    assert not opened.succeeded
    assert _terminal_descriptors() <= before


def test_close_stops_the_group_after_an_exit(terminal: pty_fixture.PtyFixture, tmp_path: Path) -> None:
    """A child that ignores the hangup stays in the window's group after its parent ends; close stops it.

    The close stopped the group only while the root process ran. Such a child
    also kept the PTY open, so the close waited until the child ended. The
    child lives longer than the test time limit.
    """
    plugin = terminal[0]
    child_pid_path = tmp_path / "group-child.pid"
    window_id = pty_fixture.open_terminal(
        terminal,
        (
            sys.executable,
            pty_fixture.PYTHON_COMMAND_OPTION,
            (
                "import pathlib, subprocess; "
                "child = subprocess.Popen(['/bin/sh', '-c', \"trap '' HUP; exec /bin/sleep 60\"]); "
                f"pathlib.Path({str(child_pid_path)!r}).write_text(str(child.pid))"
            ),
        ),
    )
    child_pid = pty_waits.wait_for_process_id(child_pid_path)
    pty_waits.wait_until(lambda: not plugin.metadata.window_open(window_id))

    assert plugin.tabs.close_tab(TabCloseRequest(window_id)).succeeded
    pty_waits.wait_for_process_exit(child_pid)


def _terminal_descriptors() -> frozenset[int]:
    descriptors = (int(entry.name) for entry in DESCRIPTORS.iterdir())
    return frozenset(filter(os.isatty, descriptors))
