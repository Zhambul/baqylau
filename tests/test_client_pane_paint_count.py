# Copyright (c) 2026 Zhambyl Yermagambet
"""A session pane writes a picture once for each burst of frames, and only when the picture changes.

A busy mirror used up to a third of a core: it painted its whole scrollback
again after each stream frame. The scoreboard wrote the same picture at each
clock tick (tests/test_client_pane_scoreboards.py).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
SESSION = "session-paint-count"
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
FRAME_COUNT = 50


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()

    def refresh_in(self) -> float:
        """Return the wait of a pane with no section.

        Returns:
            The seconds until the sections are old.

        """
        return test_client_loading.load_shared("_extension_sections").EMPTY_REFRESH_SECONDS


class _Alarm:
    """Record each alarm of the pane, in place of SIGALRM."""

    def __init__(self) -> None:
        self.alarms: list[float] = []

    def __call__(self, seconds: float) -> None:
        """Record one alarm."""
        self.alarms.append(seconds)


def _pane(monkeypatch: pytest.MonkeyPatch, alarm: _Alarm) -> object:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane_type = test_client_loading.load_shared("_pane").Pane
    return pane_type(SESSION, lambda _kind: _NoSections(), alarm)


def _frame(row: int) -> str:
    message = client_test_models.child_pane_entry(str(row), "message", {
        "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}"},
    })
    return json.dumps({"entries": [message]})


def test_burst_of_frames_paints_once(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Fifty frames set one alarm, and the alarm paints all of them in one picture.

    With no scoreboard, the pane sets no next alarm.
    """
    alarm = _Alarm()
    pane = _pane(monkeypatch, alarm)

    for row in range(1, FRAME_COUNT + 1):
        pane.apply("sessionData", _frame(row))  # type: ignore[attr-defined]
    before_tick = capsys.readouterr().out
    pane.ticked()  # type: ignore[attr-defined]
    pictures = capsys.readouterr().out.split(CLEAR)[1:]

    assert not before_tick
    assert alarm.alarms == [test_client_loading.load_shared("_pane_state").PAINT_DELAY_SECONDS]
    assert len(pictures) == 1
    assert f"message {FRAME_COUNT}" in pictures[0]
