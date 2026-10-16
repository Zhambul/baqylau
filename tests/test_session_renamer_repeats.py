# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a repeated session title reaches a tab that does not show it yet."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from domain import event_session, ids, lifecycle, session_state, work_state
from naming.errors import TerminalRenameError
from naming.renamer import SessionRenamer
from terminal import adapter as terminal_adapter
from terminal.models.values import SESSION_WINDOW_TAG, WindowInfo
from tests import (
    automatic_naming_models_one,
    automatic_naming_prompt_helper,
    automatic_naming_session_helper,
    automatic_naming_values,
    fake_terminal,
)

if TYPE_CHECKING:
    from harness.models.session import Session

SESSION = automatic_naming_values.SESSION_ID
TITLE = "VEG-7208 prod deployment and rollback"
FIRST_WINDOW = ids.WindowId("7")
RESUMED_WINDOW = ids.WindowId("1")


TITLED_FACTS = session_state.SessionFacts(
    session_id=SESSION,
    harness=ids.HarnessName("claude_code"),
    state=lifecycle.LifecycleState.RUNNING,
    working_directory="/work",
    started_at=1,
    lead_actor_id=ids.ActorId("lead"),
    title=TITLE,
    automatic_title_internal=TITLE,
)


class _FailingOnceTerminal:
    """Fail the first tab rename, as a slow kitty does, and accept the next."""

    def __init__(self) -> None:
        self.titles: list[str] = []

    def shown_window(self, _session_id: ids.SessionId) -> ids.WindowId | None:
        return FIRST_WINDOW

    def rename_session_tab(
        self,
        _session_id: ids.SessionId,
        title: str,
    ) -> terminal_adapter.SessionTerminalResult:
        self.titles.append(title)
        return terminal_adapter.SessionTerminalResult(succeeded=len(self.titles) > 1, reason="terminal title failed")


class _TabbedSession:
    """Show one session in a fake kitty window, with the one renamer of the daemon."""

    def __init__(self) -> None:
        self.sessions = automatic_naming_models_one.Sessions(_in_window(FIRST_WINDOW))
        self.terminal = fake_terminal.FakeTerminal(windows=(_window(FIRST_WINDOW),))
        adapter = terminal_adapter.TerminalAdapter(self.terminal.plugin(), self.sessions)
        self.renamer = SessionRenamer(adapter)

    def move_to(self, window_id: ids.WindowId) -> None:
        self.sessions.stored_session = _in_window(window_id)
        self.terminal.windows_on_screen = [_window(window_id)]

    def renamed_tabs(self) -> list[tuple[str, str]]:
        return [(str(window_id), title) for window_id, title in self.terminal.renamed_tabs]


TITLE_EVENT = replace(
    automatic_naming_prompt_helper.prompt_event(),
    payload=event_session.SessionTitleChanged(TITLE, work_state.TitleOrigin.AUTOMATIC),
)


def _in_window(window_id: ids.WindowId) -> Session:
    return replace(automatic_naming_session_helper.session(), terminal_window_id=window_id)


def _window(window_id: ids.WindowId) -> WindowInfo:
    return fake_terminal.window(window_id, tags={SESSION_WINDOW_TAG: str(SESSION)})


def test_resumed_tab_gets_the_repeated_title() -> None:
    """Rename the new tab of a resumed session when the harness repeats its title.

    Claude Code reports the title again when the user resumes a session in a
    new kitty tab. The read model already has that title, but the new tab
    does not show it.
    """
    tabbed = _TabbedSession()
    tabbed.renamer.applied(TITLE_EVENT, None)
    tabbed.renamer.applied(TITLE_EVENT, TITLED_FACTS)
    tabbed.move_to(RESUMED_WINDOW)
    tabbed.renamer.applied(TITLE_EVENT, TITLED_FACTS)

    assert tabbed.renamed_tabs() == [(FIRST_WINDOW, TITLE), (RESUMED_WINDOW, TITLE)]


def test_failed_rename_is_tried_again() -> None:
    """Rename the tab again when the last rename of the same title failed."""
    terminal = _FailingOnceTerminal()
    renamer = SessionRenamer(cast("terminal_adapter.TerminalAdapter", terminal))
    with pytest.raises(TerminalRenameError):
        renamer.applied(TITLE_EVENT, None)
    renamer.applied(TITLE_EVENT, TITLED_FACTS)
    renamer.applied(TITLE_EVENT, TITLED_FACTS)

    assert terminal.titles == [TITLE, TITLE]
