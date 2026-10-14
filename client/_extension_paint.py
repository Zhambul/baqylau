# Copyright (c) 2026 Zhambyl Yermagambet
"""Paint a fetched extension view in the pane: the focused item, the scroll window, and the status line."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import _render_extension_blocks
import _render_wrap
from _extension_focus import focus_items, moved

if TYPE_CHECKING:
    import os

    import _model_terminal
    from _extension_focus import FocusItem
    from _extension_pane import PaneState

# An item identifier that no item has: a focus on it marks no item of its block.
NO_ITEM = ""


def paint_view(view: _model_terminal.TerminalViewDocument, state: PaneState, size: os.terminal_size) -> None:
    """Keep the focus on an item that still exists, then paint the visible rows.

    When the focus moved, the pane scrolls as little as it can to show the
    focused item, so that Enter does not run the action of an item that the
    person cannot see.
    """
    state.focusable = focus_items(view)
    state.focus = moved(state.focusable, state.focus, "")
    state.actions = view.actions
    painted = _render_extension_blocks.view_rows(view, size.columns, _identity(state.focus))
    if state.focus != state.revealed:
        state.revealed = state.focus
        _reveal(view, painted, state, size)
    show(visible_rows(painted, state, size.lines))


def visible_rows(painted: list[str], state: PaneState, height: int) -> list[str]:
    """Show the rows from the scroll offset, and the status line at the bottom.

    Returns:
        The rows that fit in the pane.

    """
    room = _room(height)
    last_start = max(0, len(painted) - room)
    state.offset = min(state.offset, last_start)
    return [*painted[state.offset:state.offset + room], state.status]


def show(rows: list[str]) -> None:
    """Replace the pane content with the rows."""
    sys.stdout.write(_render_wrap.screen(rows))
    sys.stdout.flush()


def _room(height: int) -> int:
    # The last row of the pane is the status line.
    return max(1, height - 1)


def _reveal(
    view: _model_terminal.TerminalViewDocument, painted: list[str], state: PaneState, size: os.terminal_size,
) -> None:
    """Scroll as little as possible, so that the first row of the focused item is on the screen."""
    if state.focus is None:
        return
    row = _focus_row(view, painted, state.focus, size.columns)
    if row is None:
        return
    lowest_start = row - _room(size.lines) + 1
    state.offset = min(max(state.offset, lowest_start), row)


def _focus_row(
    view: _model_terminal.TerminalViewDocument, painted: list[str], focus: FocusItem, width: int,
) -> int | None:
    """Find the first row of the focused item.

    The focus mark is the only difference between this paint and a paint in
    which no item of the focused block has the focus.

    Returns:
        The row index, or None when the item shows no focus mark.

    """
    unmarked = _render_extension_blocks.view_rows(view, width, (focus.block_id, NO_ITEM))
    for index, (row, other) in enumerate(zip(painted, unmarked, strict=False)):
        if row != other:
            return index
    return None


def _identity(focus: FocusItem | None) -> tuple[str, str] | None:
    return None if focus is None else (focus.block_id, focus.item_id)
