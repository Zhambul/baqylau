# Copyright (c) 2026 Zhambyl Yermagambet
"""Verify that a pty screen becomes shorter like a terminal.

The question control of Claude Code makes a 40-line window 20 lines taller,
and shorter again after the answer. pyte removed the 20 lines from the top, so
the frame of Claude Code moved up, and its next changes went to the old rows.
Then the composer read took a queued message for typed text, and the "Chat
about this" control said that its message was not delivered (e2e, 2026-11-18:
7 failures of 7 runs).
"""

from __future__ import annotations

import pyte

from terminal.impl.pty.screen import TerminalScreen
from terminal.models.panes import PaneResizeRequest, SplitAxis
from terminal.models.viewport import ScreenReadRequest
from tests import terminal_pty_fixture as pty_fixture

pytest_plugins = ("tests.terminal_pty_fixture",)

COLUMNS = 20
TALL_LINES = 6
SHORT_LINES = 4
# The pty window has 40 lines. The question control removes the 20 lines that it added.
REMOVED_LINES = -20
# Claude Code writes a change from the top left cell: it goes down to the row, then writes.
CHANGE_IN_LAST_ROW = b"\x1b[H\r\x1b[3Bnew row 3\x1b[K"


def test_a_shorter_screen_keeps_its_frame() -> None:
    """Keep the frame of a program in place, so that its next change goes to the correct row."""
    screen = _screen_with_rows(SHORT_LINES)

    screen.resize(SHORT_LINES, COLUMNS)
    pyte.ByteStream(screen).feed(CHANGE_IN_LAST_ROW)

    assert _rows(screen) == ["row 0", "row 1", "row 2", "new row 3"]


def test_a_shorter_screen_keeps_the_cursor_on_it() -> None:
    """Remove lines from the top only to keep the cursor row on the screen."""
    screen = _screen_with_rows(TALL_LINES)

    screen.resize(SHORT_LINES, COLUMNS)

    assert _rows(screen) == ["row 2", "row 3", "row 4", "row 5"]
    assert screen.cursor.y == SHORT_LINES - 1


def test_a_shorter_pty_window_keeps_its_top_line(terminal: pty_fixture.PtyFixture) -> None:
    """Make a pty window shorter with a pane resize, and keep the line at its top."""
    plugin, _ = terminal
    window_id = pty_fixture.open_terminal(
        terminal,
        ("/bin/sh", pty_fixture.PYTHON_COMMAND_OPTION, r"printf 'first line\n'; exec sleep 30"),
    )
    pty_fixture.await_screen(plugin, window_id, "first line")

    response = plugin.panes.resize_pane(PaneResizeRequest(window_id, SplitAxis.VERTICAL, REMOVED_LINES))

    assert response.succeeded, response.reason
    screen = plugin.viewport.read_screen(ScreenReadRequest(window_id)).text or ""
    assert screen.partition("\n")[0] == "first line"


def _screen_with_rows(row_count: int) -> TerminalScreen:
    """Return a tall screen with one text in each of its first rows, and the cursor on the last of them.

    Returns:
        The screen.

    """
    screen = TerminalScreen(COLUMNS, TALL_LINES)
    text = "\r\n".join(f"row {row}" for row in range(row_count))
    pyte.ByteStream(screen).feed(text.encode())
    return screen


def _rows(screen: pyte.Screen) -> list[str]:
    return [line.rstrip() for line in screen.display]
