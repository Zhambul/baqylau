# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane sets its alarm to the next change that it can show, and an idle pane sleeps.

Each scoreboard woke each second for its clock, also when the clock did not
run: about 4 wakeups each second for a pane that showed the same picture. The
scoreboard now sleeps until its clock shows another time, or until its
sections are old (tests/test_client_pane_scoreboards.py). The mirror paints
only for a frame, a resize or a click.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
SESSION = "session-pane-alarms"
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
EMPTY_REFRESH_SECONDS = test_client_loading.load_shared("_extension_sections").EMPTY_REFRESH_SECONDS
PAINT_DELAY_SECONDS = test_client_loading.load_shared("_pane_state").PAINT_DELAY_SECONDS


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
        return EMPTY_REFRESH_SECONDS


def _pane(monkeypatch: pytest.MonkeyPatch, alarms: list[float]) -> object:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane_type = test_client_loading.load_shared("_pane").Pane
    return pane_type(SESSION, lambda _kind: _NoSections(), alarms.append)


def _frame(row: int) -> str:
    message = client_test_models.child_pane_entry(str(row), "message", {
        "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}"},
    })
    return json.dumps({"entries": [message]})


def test_resize_keeps_the_alarm_of_a_burst(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A resize paints the mirror and keeps the alarm of a burst: the alarm paints the later frames.

    With no scoreboard, the paint of the burst sets no next alarm.
    """
    alarms: list[float] = []
    pane = _pane(monkeypatch, alarms)
    pane.apply("sessionData", _frame(1))  # type: ignore[attr-defined]
    pane.resized()  # type: ignore[attr-defined]
    pane.apply("sessionData", _frame(2))  # type: ignore[attr-defined]
    pane.ticked()  # type: ignore[attr-defined]

    assert alarms == [PAINT_DELAY_SECONDS]
    assert "message 2" in capsys.readouterr().out.split(CLEAR)[-1]
