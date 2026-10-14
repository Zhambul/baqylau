# Copyright (c) 2026 Zhambyl Yermagambet
"""Finish only the session that lost its window, whatever the time of the window tag.

The pane thread writes the window tag of a new session after the engine reads
the window. A liveness scan can therefore see the tag of the old session. Two
cases must not finish a session that still runs:

- One CLI changed its session, for example with `/clear`. The newer session
  keeps the window, and only the older session is displaced.
- A session runs a CLI from one of its tools, for example `claude -p`. That CLI
  is a descendant in the owner's window, and the owner does not displace it.
"""

from __future__ import annotations

import os
from dataclasses import replace

from terminal.models import values
from terminal.processes import with_descendants
from tests.fake_terminal import window
from tests.liveness_handoff_support import Scans, cli_session

OLD = "session-old"
NEW = "session-new"
OWNER = "session-owner"
NESTED = "session-nested"


def _tagged(owner: str, process_id: int) -> values.WindowInfo:
    tagged = window(1, tags={values.SESSION_WINDOW_TAG: owner})
    return replace(tagged, processes=(values.WindowProcess(process_id, ("cli",)),))


def test_newer_session_of_one_cli_keeps_window() -> None:
    """After `/clear`, the newer session keeps the window while the tag names the older one."""
    cli = os.getpid()
    scans = Scans((cli_session(NEW, cli), cli_session(OLD, cli)))

    assert not scans.displaced((_tagged(OLD, cli),))
    assert scans.displaced((_tagged(NEW, cli),)) == [OLD]


def test_cli_run_from_a_tool_is_not_displaced() -> None:
    """The window keeps the owner's tag, and the CLI of the nested session is a descendant in it."""
    owner_cli = os.getppid()
    nested = cli_session(NESTED, os.getpid())
    scans = Scans((nested, cli_session(OWNER, owner_cli)))
    snapshot = with_descendants((_tagged(OWNER, owner_cli),))

    assert not scans.displaced(snapshot)
