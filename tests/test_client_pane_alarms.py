# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane sets its alarm to the next change that it can show, and an idle pane sleeps.

Each scoreboard woke each second for its clock, also when the clock did not
run: about 4 wakeups each second for a pane that showed the same picture. The
scoreboard now sleeps until its clock shows another time, or until its
sections are old.
"""

from __future__ import annotations

import json
import time

import pytest

from tests import client_test_models, test_client_loading

WIDTH = 80
SESSION = "session-pane-alarms"
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
# Fifty seconds past the hour: the next whole minute comes in ten seconds.
PAST_THE_HOUR = 3650.0
EMPTY_REFRESH_SECONDS = test_client_loading.load_shared("_extension_sections").EMPTY_REFRESH_SECONDS
PAINT_DELAY_SECONDS = test_client_loading.load_shared("_pane_signals").PAINT_DELAY_SECONDS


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


def _pane(monkeypatch: pytest.MonkeyPatch, kind: str, alarms: list[float]) -> object:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    return test_client_loading.load_shared("terminal_pane").Pane(kind, SESSION, _NoSections(), alarms.append)


def _frame(row: int) -> str:
    message = client_test_models.child_pane_entry(str(row), "message", {
        "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}"},
    })
    return json.dumps({"entries": [message]})


def test_paint_shows_the_frames_of_a_set_alarm(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A resize paint shows the frames of a set alarm and stops it, and a later frame sets a new alarm.

    If the pane still waited for the stopped alarm, it would paint no later frame.
    """
    alarms: list[float] = []
    pane = _pane(monkeypatch, "mirror", alarms)
    pane.apply("sessionData", _frame(1))  # type: ignore[attr-defined]
    pane.resized()  # type: ignore[attr-defined]
    pane.apply("sessionData", _frame(2))  # type: ignore[attr-defined]
    pane.ticked()  # type: ignore[attr-defined]

    assert alarms == [PAINT_DELAY_SECONDS, 0, PAINT_DELAY_SECONDS, 0]
    assert "message 2" in capsys.readouterr().out.split(CLEAR)[-1]


@pytest.mark.parametrize(
    ("active", "active_seconds", "next_alarm"),
    [
        # The lead does not work: the scoreboard sleeps until its sections are old.
        (False, 5.0, EMPTY_REFRESH_SECONDS),
        # The clock shows seconds: the next whole second.
        (True, 5.25, 0.75),
        # The clock shows minutes from one hour: the next whole minute.
        (True, PAST_THE_HOUR, 10.0),
    ],
)
def test_scoreboard_alarm_is_its_next_change(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    active: bool,
    active_seconds: float,
    next_alarm: float,
) -> None:
    """A scoreboard sets its alarm to the next time that its clock or its sections can change."""
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    alarms: list[float] = []
    pane = _pane(monkeypatch, "scoreboard", alarms)
    pane.model.apply_snapshot({  # type: ignore[attr-defined]
        "cursor": 1,
        "session": {"session_id": SESSION, "lead_actor_id": "lead"},
        "actors": [{"actor_id": "lead", "statistics": {"active_seconds": active_seconds, "active": active}}],
    })
    pane.paint()  # type: ignore[attr-defined]
    capsys.readouterr()

    assert alarms == [pytest.approx(next_alarm)]
