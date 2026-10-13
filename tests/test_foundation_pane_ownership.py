# Copyright (c) 2026 Zhambyl Yermagambet
"""A CLI that a live session starts in its own window does not take that window."""

from __future__ import annotations

from tests import (
    canonical_foundation_components as foundation_components,
    foundation_dependencies,
    foundation_test_events,
    foundation_test_interpreter,
    foundation_test_reactions,
)

IGNORED_TRANSLATION = foundation_components.raw_events.TranslationResult(
    (), foundation_dependencies.domain.domain_records.RecordedTranslationDecision.IGNORED_NONSEMANTIC,
)
OWNER_ID = foundation_dependencies.domain.domain_ids.SessionId("session-owner")
NESTED_ID = foundation_dependencies.domain.domain_ids.SessionId("session-nested")
WINDOW_ID = foundation_dependencies.domain.domain_ids.WindowId("the-owner-tab")
OWNER_PROCESS_ID = 4242
NESTED_PROCESS_ID = 4343


class _Sessions:
    """Find each session of one window by its identifier."""

    def __init__(self, *sessions: foundation_dependencies.engine.Session) -> None:
        """Store the sessions."""
        self._sessions = {session.session_id: session for session in sessions}

    def find(
        self, session_id: foundation_dependencies.domain.domain_ids.SessionId,
    ) -> foundation_dependencies.engine.Session | None:
        """Find one session.

        Returns:
            The session, or None.

        """
        return self._sessions.get(session_id)


def _session(
    session_id: foundation_dependencies.domain.domain_ids.SessionId, harness_process_id: int,
) -> foundation_dependencies.engine.Session:
    return foundation_dependencies.standard.replace(
        foundation_test_events.example_session(str(session_id)),
        terminal_window_id=WINDOW_ID,
        harness_process_id=harness_process_id,
        plugin=foundation_test_reactions.example_plugin(IGNORED_TRANSLATION),
    )


def _opened_after_start(nested_process_id: int) -> list[foundation_test_interpreter.TerminalCall]:
    terminal = foundation_test_interpreter.RecordingTerminal()
    terminal.window_owner = OWNER_ID
    reaction = foundation_components.reaction.PaneCanonicalEventReaction(
        terminal,
        _Sessions(_session(OWNER_ID, OWNER_PROCESS_ID), _session(NESTED_ID, nested_process_id)),
        foundation_test_events.PaneWidths(),
    )
    reaction.react(foundation_test_events.session_started_event(session_id=str(NESTED_ID)))
    return [call for call in terminal.calls if call[0] == "open"]


def test_nested_cli_does_not_take_window() -> None:
    """Verify a CLI that a live session starts from a tool does not take the session's window."""
    assert not _opened_after_start(NESTED_PROCESS_ID)


def test_same_cli_new_session_takes_window() -> None:
    """Verify the owner's own CLI that changes its session still moves the window with it."""
    assert _opened_after_start(OWNER_PROCESS_ID) == [("open", NESTED_ID, WINDOW_ID)]
