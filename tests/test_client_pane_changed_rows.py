# Copyright (c) 2026 Zhambyl Yermagambet
"""A mirror pane writes a new frame in place, and it paints the whole picture after a resize or a connect.

A busy mirror wrote its whole picture at each paint. The terminal can change
its screen when it resizes, and a program can write to the terminal while the
pane connects again, so then the pane paints the whole picture.
"""

from __future__ import annotations

import json
import os
import pty
import sys
import termios
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
LINES = 10
SESSION = "session-changed-rows"
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
MESSAGE_COUNT = 40
NEW_MESSAGE = "message 41"
OLD_MESSAGE = "message 35"


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _frame(row: int) -> str:
    message = client_test_models.child_pane_entry(str(row), "message", {
        "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}"},
    })
    return json.dumps({"entries": [message]})


def _painted_mirror(monkeypatch: pytest.MonkeyPatch) -> object:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setenv("LINES", str(LINES))
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = test_client_loading.load_shared("terminal_pane").Pane("mirror", SESSION, _NoSections())
    for row in range(1, MESSAGE_COUNT + 1):
        pane.apply("sessionData", _frame(row))
    pane.paint()
    return pane


def test_new_frame_writes_in_place(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The first paint is whole, and a new frame writes only the rows from the first changed row."""
    pane = _painted_mirror(monkeypatch)
    whole = capsys.readouterr().out

    pane.apply("sessionData", _frame(MESSAGE_COUNT + 1))  # type: ignore[attr-defined]
    pane.paint()  # type: ignore[attr-defined]
    in_place = capsys.readouterr().out

    assert CLEAR in whole
    assert CLEAR not in in_place
    assert NEW_MESSAGE in in_place
    assert OLD_MESSAGE not in in_place
    assert len(in_place) * 4 < len(whole)


def test_resize_and_connect_paint_whole(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A resize signal and a new connect paint the whole picture, also when it did not change."""
    pane = _painted_mirror(monkeypatch)
    capsys.readouterr()

    pane.paint()  # type: ignore[attr-defined]
    unchanged = capsys.readouterr().out
    pane.resized()  # type: ignore[attr-defined]
    resized = capsys.readouterr().out
    pane.paint_whole()  # type: ignore[attr-defined]
    connected = capsys.readouterr().out

    assert not unchanged
    assert CLEAR in resized
    assert CLEAR in connected


def test_pane_shows_no_typed_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The terminal does not show a typed key, because a line feed would move the rows that the pane wrote."""
    controller, terminal = pty.openpty()
    with os.fdopen(terminal, "r") as typed, os.fdopen(controller, "rb"):
        monkeypatch.setattr(sys, "stdin", typed)
        test_client_loading.load_shared("_pane_signals").quiet_input()

        assert not termios.tcgetattr(typed)[3] & termios.ECHO
