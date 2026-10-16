# Copyright (c) 2026 Zhambyl Yermagambet
"""A session pane writes a picture once for each burst of frames, and only when the picture changes.

A busy mirror used up to a third of a core: it painted its whole scrollback
again after each stream frame. The scoreboard wrote the same picture at each
clock tick.
"""

from __future__ import annotations

import json
import re
import time
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
SESSION = "session-paint-count"
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
# The start of a whole picture, or of a write of the changed rows in place.
WRITE = re.compile(r"\x1b\[H\x1b\[2J\x1b\[3J|\x1b\[\d+H\x1b\[J")
FRAME_COUNT = 50
TICK_COUNT = 10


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


def _pane(monkeypatch: pytest.MonkeyPatch, kind: str, alarm: _Alarm | None = None) -> object:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane_type = test_client_loading.load_shared("terminal_pane").Pane
    return pane_type(kind, SESSION, _NoSections(), alarm or _Alarm())


def _frame(row: int) -> str:
    message = client_test_models.child_pane_entry(str(row), "message", {
        "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}"},
    })
    return json.dumps({"entries": [message]})


def test_burst_of_frames_paints_once(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Fifty frames set one alarm, and the alarm paints all of them in one picture; the mirror sets no next alarm."""
    alarm = _Alarm()
    pane = _pane(monkeypatch, "mirror", alarm)

    for row in range(1, FRAME_COUNT + 1):
        pane.apply("sessionData", _frame(row))  # type: ignore[attr-defined]
    before_tick = capsys.readouterr().out
    pane.ticked()  # type: ignore[attr-defined]
    pictures = capsys.readouterr().out.split(CLEAR)[1:]

    assert not before_tick
    assert alarm.alarms == [test_client_loading.load_shared("_pane_signals").PAINT_DELAY_SECONDS, 0]
    assert len(pictures) == 1
    assert f"message {FRAME_COUNT}" in pictures[0]


def _ticked_pictures(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *, active: bool,
) -> int:
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    pane = _pane(monkeypatch, "scoreboard")
    pane.model.apply_snapshot({  # type: ignore[attr-defined]
        "cursor": 1,
        "session": {"session_id": SESSION, "lead_actor_id": "lead"},
        "actors": [{"actor_id": "lead", "statistics": {"active_seconds": 5.0, "active": active}}],
    })
    for _ in range(TICK_COUNT):
        now[0] += 1
        pane.ticked()  # type: ignore[attr-defined]
    return len(WRITE.findall(capsys.readouterr().out))


def test_clock_tick_writes_only_a_changed_picture(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Ten ticks of a stopped clock write one picture, and ten ticks of a running clock write ten."""
    assert _ticked_pictures(monkeypatch, capsys, active=False) == 1
    assert _ticked_pictures(monkeypatch, capsys, active=True) == TICK_COUNT
