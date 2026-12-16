# Copyright (c) 2026 Zhambyl Yermagambet
"""An idle browser session stream reads only the terminal and the errors each second.

The stream read the complete application state of its session each second:
about ten store reads, also when no commit changed the store. The stored parts
change only by a commit, and each commit sends a notice, so the stream keeps
them while no notice comes.
"""

from __future__ import annotations

import asyncio
from unittest.mock import Mock, call

from api.sessiondata import stream_session_models, stream_session_updates
from core.change_signal import STORE_CHANGE, ChangeSignal
from domain import composer, ids as domain_ids
from tests import terminal_draft_support
from tests.terminal_draft_service import service

SESSION = domain_ids.SessionId("session-one")
WEB_EDIT_TIME = 2_000
TERMINAL_EDIT_TIME = 3_000
WEB_DRAFT = composer.ComposerDraft("web edit", "browser-one", WEB_EDIT_TIME)
TERMINAL_DRAFT = composer.ComposerDraft("terminal edit", "terminal", TERMINAL_EDIT_TIME)


def test_unchanged_snapshot_keeps_stored_parts() -> None:
    """Keep the stored parts of an unchanged snapshot, and make a complete read when the typed text changes."""
    states = terminal_draft_support.TerminalStates("test")
    workspaces = terminal_draft_support.Workspaces()
    application = service(states, workspaces, [1.0, 3.0])
    first = application.snapshot(SESSION)
    # A write that no notice tells of is not in a read that keeps the stored parts.
    workspaces.save_composer_draft(SESSION, WEB_DRAFT)

    assert application.snapshot(SESSION, first) == first
    states.text = TERMINAL_DRAFT.text
    assert application.snapshot(SESSION, first).composer.draft == TERMINAL_DRAFT


async def _check_reads() -> None:
    signal = ChangeSignal()
    states = terminal_draft_support.TerminalStates("test")
    application = Mock(wraps=service(states, terminal_draft_support.Workspaces(), [1.0]))
    state = stream_session_models.SessionFrameState(0, None, 0, changes=signal)
    await stream_session_updates.next_application_frame(application, SESSION, state)
    await stream_session_updates.read_application(application, SESSION, state)
    signal.publish(STORE_CHANGE)
    await stream_session_updates.read_application(application, SESSION, state)
    complete_read = call(SESSION, None)
    assert application.snapshot.call_args_list == [complete_read, call(SESSION, state.application), complete_read]


def test_stream_reads_stored_parts_after_a_notice() -> None:
    """Keep the stored parts while no notice comes, and read them again after a notice."""
    asyncio.run(_check_reads())
