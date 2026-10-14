# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer a pane gesture with a bad number as caller input, not as an internal error.

A bare `ValueError` is an internal bug: the API answers it with 500 and an
`errors` row. A kitty key map can run `setpct 150` or `grow 0`, and a grow can
leave a pane width that rounds to 100 percent after the resize was done.
"""

from __future__ import annotations

import pytest

from domain.errors import UnsupportedRequestError
from domain.ids import SessionId, WindowId
from terminal.adapter import TerminalAdapter
from terminal.models.values import ACTIVITY_PANE_TAG, SESSION_WINDOW_TAG
from terminal.panes.commands import PaneCommandService
from terminal.services.panes import PaneWidthService
from tests.fake_terminal import FakeSessions, FakeTerminal, window
from tests.plugin_tests import support_audit

SESSION = SessionId("session-one")
HOST = "7"
PANE = "8"
WORK = "/work"
HOST_COLUMNS = 120
PANE_COLUMNS = 40
OUT_OF_RANGE_PERCENT = 150
# The host keeps 1 of 200 columns after the grow: the pane is 99.5 percent.
EDGE_HOST_COLUMNS = 1
EDGE_PANE_COLUMNS = 198
EDGE_WIDTH_PERCENT = 99


class _Widths:
    def __init__(self) -> None:
        self.rows: dict[str, int] = {}

    def width_percent(self, working_directory: str) -> int | None:
        return self.rows.get(working_directory)

    def remember_width(self, working_directory: str, width_percent: int) -> None:
        self.rows[working_directory] = width_percent


def _service(widths: _Widths, host_columns: int, pane_columns: int) -> PaneCommandService:
    terminal = FakeTerminal(
        windows=[
            window(HOST, tags={SESSION_WINDOW_TAG: str(SESSION)}, columns=host_columns),
            window(PANE, tags={ACTIVITY_PANE_TAG: str(SESSION)}, columns=pane_columns, is_first_in_tab=False),
        ],
    )
    adapter = TerminalAdapter(terminal.plugin(), FakeSessions({str(SESSION): HOST}))
    return PaneCommandService(adapter, PaneWidthService(widths), support_audit.silent_audit())


def test_percent_out_of_range_is_caller_input() -> None:
    """Refuse a percent outside 1 to 99 as caller input."""
    service = _service(_Widths(), HOST_COLUMNS, PANE_COLUMNS)

    with pytest.raises(UnsupportedRequestError):
        service.set_percent(WindowId(HOST), WORK, OUT_OF_RANGE_PERCENT)


def test_resize_of_no_columns_is_caller_input() -> None:
    """Refuse a resize step of no columns as caller input."""
    service = _service(_Widths(), HOST_COLUMNS, PANE_COLUMNS)

    with pytest.raises(UnsupportedRequestError):
        service.grow(WindowId(HOST), WORK, 0)


def test_grow_to_the_edge_keeps_a_valid_width() -> None:
    """Remember an edge width as 99 percent; 99.5 percent rounds to 100 percent."""
    widths = _Widths()

    grown = _service(widths, EDGE_HOST_COLUMNS, EDGE_PANE_COLUMNS).grow(WindowId(HOST), WORK, 1)

    assert grown.succeeded
    assert widths.rows == {WORK: EDGE_WIDTH_PERCENT}
