# Copyright (c) 2026 Zhambyl Yermagambet
"""Terminal adapter pane lifecycle tests."""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType

import pytest

from core.daemon.contract import HOST_ADDRESS, PORT_NUMBER
from terminal.adapter import SessionPaneRequest, TerminalAdapter
from terminal.models.values import ACTIVITY_PANE_TAG, SCOREBOARD_PANE_TAG, SESSION_WINDOW_TAG
from tests.fake_terminal import FakeSessions, FakeTerminal, window
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_terminal import pane_terminal
from tests.plugin_tests.terminal_plugin_values import PRIMARY_SESSION, PRIMARY_WINDOW

SCOREBOARD_LINE_COUNT = 5
LONE_PANE_ID = "lone-pane"
CLIENT_DIRECTORY = Path(__file__).parents[2] / "client"
MIRROR_CLIENT = str(CLIENT_DIRECTORY / "terminal_pane.py")
SCOREBOARD_CLIENT = str(CLIENT_DIRECTORY / "terminal_scoreboard.py")
MIRROR_ENVIRONMENT = MappingProxyType({"MallocLargeCache": "0"})


def test_terminal_adapter_opens_canon_processes() -> None:
    """Verify terminal adapter opens canonical processes with generic tags."""
    terminal, adapter = pane_terminal()

    result = adapter.open_session_panes(
        SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT),
    )

    assert result.succeeded
    _assert_terminal_pane_layout(terminal)
    # The mirror client is told where the daemon listens and which stream to
    # open: a pane imports nothing of ours, so everything it cannot observe is
    # argv. The scoreboard client only sends its terminal to the mirror process
    # of the session, so it gets the session and no daemon address.
    assert [request.command[1:] for request in terminal.opened_panes] == [
        (MIRROR_CLIENT, HOST_ADDRESS, str(PORT_NUMBER), fixture.SESSION_ONE_ID),
        ("-I", "-S", SCOREBOARD_CLIENT, fixture.SESSION_ONE_ID),
    ]
    # Only the mirror process keeps a model, and it gives freed large blocks back.
    environments = [dict(request.environment) for request in terminal.opened_panes]
    assert environments == [MIRROR_ENVIRONMENT, {}]


def _assert_terminal_pane_layout(terminal: FakeTerminal) -> None:
    """Verify the generic tags, anchors, and focus of session panes."""
    assert terminal.tagged == [(fixture.WINDOW_ONE_ID, {SESSION_WINDOW_TAG: fixture.SESSION_ONE_ID})]
    assert [dict(request.tags) for request in terminal.opened_panes] == [
        {ACTIVITY_PANE_TAG: fixture.SESSION_ONE_ID},
        {SCOREBOARD_PANE_TAG: fixture.SESSION_ONE_ID},
    ]
    # The anchor is stated as intent, never as one terminal's match syntax.
    assert terminal.opened_panes[0].anchor.window_id == fixture.WINDOW_ONE_ID
    assert terminal.opened_panes[1].anchor.tag == (ACTIVITY_PANE_TAG, fixture.SESSION_ONE_ID)
    assert terminal.focused == [fixture.WINDOW_ONE_ID]


def test_pane_process_that_exits_on_startup() -> None:
    """A launch is not a pane until the pane is still there.

    Measured (session 11b25475, 2026-08-17): the pane processes died on their
    first import, every time. kitty had made the window, so `open_pane` reported
    success; the window vanished with the process, and the composite failed with
    "scoreboard pane is not open" — a symptom of the symptom. Now the reason names
    the thing that happened.
    """
    terminal = FakeTerminal(
        windows=[window(fixture.WINDOW_ONE_ID, tags={})],
        current_window=fixture.WINDOW_ONE_ID,
        pane_processes_die=True,
    )
    adapter = TerminalAdapter(terminal.plugin(), FakeSessions({fixture.SESSION_ONE_ID: fixture.WINDOW_ONE_ID}))

    result = adapter.open_session_panes(
        SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT),
    )

    assert not result.succeeded
    assert result.reason == "mirror pane process exited on startup"


def test_terminal_adapter_settles_scoreboard() -> None:
    """Verify terminal adapter settles the scoreboard on its five rows."""
    terminal, adapter = pane_terminal()

    adapter.open_session_panes(SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT))

    scoreboards = [found for found in terminal.windows() if found.tags.get(SCOREBOARD_PANE_TAG)]
    scoreboard = scoreboards[0]
    assert scoreboard.lines == SCOREBOARD_LINE_COUNT
    assert terminal.resized == [(scoreboard.window_id, "vertical", 2)]


def test_terminal_adapter_leaves_panes_it_finds() -> None:
    """Verify terminal adapter leaves panes it finds already open."""
    terminal, adapter = pane_terminal()
    adapter.open_session_panes(SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT))
    terminal.opened_panes.clear()

    adapter.open_session_panes(SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT))

    assert terminal.opened_panes == []


@pytest.mark.parametrize("lone_tag", [ACTIVITY_PANE_TAG, SCOREBOARD_PANE_TAG])
def test_adapter_opens_a_lone_pane_as_a_pair(lone_tag: str) -> None:
    """A pane whose pair is gone closes first, and then both panes open.

    The scoreboard program sends its terminal to the mirror process of its
    session. An old mirror whose scoreboard closed does not listen for it, so a
    new scoreboard needs a new mirror.
    """
    lone_pane = window(LONE_PANE_ID, tags={lone_tag: fixture.SESSION_ONE_ID}, is_first_in_tab=False)
    terminal = FakeTerminal(
        windows=[window(fixture.WINDOW_ONE_ID, tags={}), lone_pane],
        current_window=fixture.WINDOW_ONE_ID,
    )
    adapter = TerminalAdapter(terminal.plugin(), FakeSessions({fixture.SESSION_ONE_ID: fixture.WINDOW_ONE_ID}))

    result = adapter.open_session_panes(
        SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT),
    )

    assert result.succeeded
    assert terminal.closed_panes == [LONE_PANE_ID]
    _assert_terminal_pane_layout(terminal)


def test_terminal_adapter_close_removes_session() -> None:
    """Verify terminal adapter close removes the session window tag."""
    terminal, adapter = pane_terminal()
    adapter.open_session_panes(SessionPaneRequest(PRIMARY_SESSION, PRIMARY_WINDOW, fixture.PANE_WIDTH_PERCENT))
    terminal.tagged.clear()

    result = adapter.close_session_panes(PRIMARY_SESSION)

    assert result.succeeded
    assert terminal.tagged == [(fixture.WINDOW_ONE_ID, {SESSION_WINDOW_TAG: ""})]
    assert terminal.cleared == [fixture.WINDOW_ONE_ID]
    assert not any(found.tags.get(ACTIVITY_PANE_TAG) for found in terminal.windows())


@pytest.mark.parametrize("scoreboard_tab", ["old", "new"])
def test_moved_session_rebuilds_both_panes_in_its_tab(scoreboard_tab: str) -> None:
    """Replace a misplaced pair and leave the other session in the focused tab."""
    host = window(PRIMARY_WINDOW, tab_id="new", tags={SESSION_WINDOW_TAG: PRIMARY_SESSION})
    other = window("other", tab_id="old", tags={SESSION_WINDOW_TAG: "other-session"})
    mirror = window("mirror", tab_id="old", tags={ACTIVITY_PANE_TAG: PRIMARY_SESSION})
    board = window("board", tab_id=scoreboard_tab, tags={SCOREBOARD_PANE_TAG: PRIMARY_SESSION})
    unrelated = window("keep", tab_id="old", tags={ACTIVITY_PANE_TAG: "other-session"})
    terminal = FakeTerminal([host, other, mirror, board, unrelated], current_window=other.window_id)
    adapter = TerminalAdapter(terminal.plugin(), FakeSessions({PRIMARY_SESSION: PRIMARY_WINDOW}))

    assert not adapter.session_panes_are_open(PRIMARY_SESSION)
    assert adapter.toggle_session_panes(PRIMARY_SESSION, fixture.PANE_WIDTH_PERCENT).succeeded
    assert terminal.closed_panes == ["board", "mirror"]
    assert adapter.session_panes_are_open(PRIMARY_SESSION)
    assert all(request.same_tab_as == PRIMARY_WINDOW for request in terminal.opened_panes)
    assert other in terminal.windows()
    assert unrelated in terminal.windows()
