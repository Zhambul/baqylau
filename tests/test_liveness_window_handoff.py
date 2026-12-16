# Copyright (c) 2026 Zhambyl Yermagambet
"""Finish only the session that lost its window, whatever the time of the window tag.

The pane thread writes the window tag of a new session after the engine reads
the window. A liveness scan can therefore see the tag of the old session. Two
cases must not finish a session that still runs:

- One CLI changed its session, for example with `/clear`. The newer session
  keeps the window, and only the older session is displaced.
- A session runs a CLI from one of its tools, for example `claude -p`. That CLI
  is a descendant in the owner's window, and the owner does not displace it.
- One OpenCode2 terminal shows its sessions as tabs. A session in a tab that
  is not shown goes on with its turn, and the native plugin ends its run.
- `/new` ends the old session, and the tag still names it. A tag of a session
  that does not run gives the window to no session.
- The engine keeps one read of the windows for up to one second, and many
  source passes use it. Only a new read can confirm a new owner, because the
  tag can be old in that read.
"""

from __future__ import annotations

import os
from dataclasses import replace

from domain.ids import WindowId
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


def test_session_in_hidden_tab_is_not_displaced() -> None:
    """The tag names the shown tab, and the session in the other tab still runs its turn."""
    cli = os.getpid()
    scans = Scans((
        cli_session(NEW, cli, reports_terminal_detach=True), cli_session(OLD, cli, reports_terminal_detach=True),
    ))

    assert not scans.displaced((_tagged(NEW, cli),))


def test_finished_session_tag_keeps_new_session() -> None:
    """After `/new`, the tag of the ended session does not displace the new session of the same CLI."""
    cli = os.getpid()
    scans = Scans((cli_session(NEW, cli),))

    assert not scans.displaced((_tagged(OLD, cli),))


def test_one_read_confirms_no_new_owner() -> None:
    """A read that shows the tag of another running session is used again; it does not displace the session."""
    cli = os.getpid()
    owner = cli_session(OWNER, os.getppid())
    scans = Scans((cli_session(NEW, cli), owner))

    assert not scans.displaced_in_one_read((_tagged(OWNER, cli),))
    assert scans.displaced((_tagged(OWNER, cli),)) == [NEW]


def test_tag_of_session_in_another_window_is_stale() -> None:
    """Keep the live process when the tagged session has a different window."""
    cli = os.getpid()
    moved = replace(cli_session(NEW, os.getppid()), terminal_window_id=WindowId("2"))
    scans = Scans((moved, cli_session(OLD, cli)))

    assert not scans.displaced((_tagged(NEW, cli),))
