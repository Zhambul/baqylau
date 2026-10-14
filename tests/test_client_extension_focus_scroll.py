# Copyright (c) 2026 Zhambyl Yermagambet
"""A focus move in an extension pane scrolls, so that the focused item is on the screen.

Up and down moved only the focus, and the pane showed the rows from its scroll
offset. In a view longer than the pane, the focus went below the last row, and
Enter ran the action of an item that the person could not see.
"""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from tests import test_client_loading

if TYPE_CHECKING:
    import pytest

pane = test_client_loading.load_shared("_extension_pane")
paint = test_client_loading.load_shared("_extension_paint")
user_input = test_client_loading.load_shared("_extension_input")
terminal = test_client_loading.load_shared("_model_terminal")
TARGET = pane.ExtensionPaneTarget("127.0.0.1", 1, "test.git", "test.git.tree", "{}")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
FOCUS_MARK = "\u203a "
ENTRIES = 60
PANE_ROWS = 20
DOWN_PRESSES = 30
SIZE = os.terminal_size((80, PANE_ROWS))


def _entry(index: int) -> dict[str, object]:
    label = {"spans": [{"text": f"file-{index}.py"}]}
    return {"item_id": f"f{index}", "label": label}


def _long_view() -> object:
    entries = [_entry(index) for index in range(ENTRIES)]
    return terminal.TerminalViewDocument.model_validate({
        "title": "Git", "blocks": [{"kind": "list", "block_id": "changes", "entries": entries}],
    })


def _focused_label(rows: list[str]) -> str:
    for row in rows:
        plain = ANSI.sub("", row)
        if FOCUS_MARK in plain:
            return plain.split(FOCUS_MARK)[1].strip()
    return ""


def test_focus_move_shows_the_focused_item(monkeypatch: pytest.MonkeyPatch) -> None:
    """Down past the last row scrolls down, and up past the first row scrolls up."""
    shown: list[list[str]] = []
    monkeypatch.setattr(paint, "show", shown.append)
    monkeypatch.setattr(user_input.shutil, "get_terminal_size", lambda *_arguments: SIZE)
    view = _long_view()
    state = pane.PaneState()

    paint.paint_view(view, state, SIZE)
    for _ in range(DOWN_PRESSES):
        user_input.apply_key("down", state, TARGET)
        paint.paint_view(view, state, SIZE)
    down_label = _focused_label(shown[-1])
    for _ in range(DOWN_PRESSES):
        user_input.apply_key("up", state, TARGET)
        paint.paint_view(view, state, SIZE)

    assert down_label == f"file-{DOWN_PRESSES}.py"
    assert _focused_label(shown[-1]) == "file-0.py"


def test_page_scroll_leaves_the_focus(monkeypatch: pytest.MonkeyPatch) -> None:
    """PgDn scrolls the view, and the next paint does not scroll back to the focus."""
    monkeypatch.setattr(paint, "show", lambda _rows: None)
    monkeypatch.setattr(user_input.shutil, "get_terminal_size", lambda *_arguments: SIZE)
    view = _long_view()
    state = pane.PaneState()

    paint.paint_view(view, state, SIZE)
    user_input.apply_key("page_down", state, TARGET)
    paint.paint_view(view, state, SIZE)

    assert state.focus.item_id == "f0"
    assert state.offset == PANE_ROWS - 2
