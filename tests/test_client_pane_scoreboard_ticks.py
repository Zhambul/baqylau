# Copyright (c) 2026 Zhambyl Yermagambet
"""The pane paints its scoreboard at the tick of the scoreboard clock, and both views for a frame burst.

Each scoreboard woke each second for its clock, also when the clock did not
run, and wrote the same picture at each tick. The scoreboard now sleeps until
its clock shows another time, or until its sections are old, and a tick
writes only a changed picture. A tick paints no mirror picture.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import time
from typing import TYPE_CHECKING

import pytest

from tests import (
    client_test_models,
    client_test_scoreboard_panes as panes,
    client_test_scoreboards as scoreboards,
    test_client_loading,
)

if TYPE_CHECKING:
    import socket
    from collections.abc import Iterator

TICK_COUNT = 10
# A tick of a stopped clock writes nothing, so the read waits this long for nothing.
QUIET_SECONDS = 0.3
# Fifty seconds past the hour: the next whole minute comes in ten seconds.
PAST_THE_HOUR = 3650.0
RESET = "\x1b[0m"
# The start of a whole picture, or of a write of the changed rows in place.
WRITE = re.compile(r"\x1b\[H\x1b\[2J\x1b\[3J|\x1b\[\d+H\x1b\[J")
FRAME_TEXT = "make frame"
STREAM_COMMANDS = "8 cmds"
PAINT_DELAY_SECONDS = test_client_loading.load_shared("_pane_state").PAINT_DELAY_SECONDS
pytestmark = pytest.mark.usefixtures("directory")


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket and the lock of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


@pytest.mark.parametrize(
    ("active", "active_seconds", "next_alarm"),
    [
        # The lead does not work: the scoreboard sleeps until its sections are old.
        (False, panes.ACTIVE_SECONDS, panes.EMPTY_REFRESH_SECONDS),
        # The clock shows seconds: the next whole second.
        (True, 5.25, 0.75),
        # The clock shows minutes from one hour: the next whole minute.
        (True, PAST_THE_HOUR, 10.0),
    ],
)
def test_scoreboard_tick_is_its_next_change(
    monkeypatch: pytest.MonkeyPatch, *, active: bool, active_seconds: float, next_alarm: float,
) -> None:
    """A scoreboard sets the alarm to the next time that its clock or its sections can change.

    With no scoreboard, the mirror sets no alarm.
    """
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    alarms: list[float] = []
    pane = panes.scoreboard_pane(monkeypatch, alarms)
    pane.model.apply_snapshot(panes.snapshot(active_seconds=active_seconds, active=active))  # type: ignore[attr-defined]
    pane.paint()  # type: ignore[attr-defined]
    painted_alone = list(alarms)
    with panes.sent_screen(pane) as (reader, _connection):
        pane.paint()  # type: ignore[attr-defined]
        scoreboards.read_until(reader, "cmds")

    assert not painted_alone
    assert alarms[-1] == pytest.approx(next_alarm)


@pytest.mark.parametrize(("active", "pictures"), [(False, 0), (True, TICK_COUNT)])
def test_tick_writes_only_a_changed_scoreboard(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *, active: bool, pictures: int,
) -> None:
    """Ten ticks of a stopped clock write nothing, and ten ticks of a running clock write ten pictures."""
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    pane = panes.scoreboard_pane(monkeypatch)
    pane.model.apply_snapshot(panes.snapshot(active_seconds=panes.ACTIVE_SECONDS, active=active))  # type: ignore[attr-defined]
    with panes.sent_screen(pane) as (reader, _connection):
        scoreboards.read_until(reader, "cmds")
        capsys.readouterr()
        written = ""
        for _ in range(TICK_COUNT):
            now[0] += 1
            pane.ticked()  # type: ignore[attr-defined]
            written += scoreboards.read_until(reader, RESET, QUIET_SECONDS)

    assert not capsys.readouterr().out
    assert len(WRITE.findall(written)) == pictures


def test_frame_burst_paints_both_views(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The paint at the end of a burst shows the frames in the mirror and in the scoreboard, and sets the tick."""
    alarms: list[float] = []
    pane = panes.scoreboard_pane(monkeypatch, alarms)
    with panes.sent_screen(pane) as (reader, _connection):
        scoreboards.read_until(reader, panes.COMMAND_TEXT)
        pane.apply("sessionData", json.dumps(_frame()))  # type: ignore[attr-defined]
        pane.ticked()  # type: ignore[attr-defined]
        painted = scoreboards.read_until(reader, STREAM_COMMANDS)

    assert STREAM_COMMANDS in painted
    assert FRAME_TEXT in capsys.readouterr().out
    assert alarms[-2:] == [PAINT_DELAY_SECONDS, panes.EMPTY_REFRESH_SECONDS]


def test_scoreboard_during_load_paints_after_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """A scoreboard that comes while the pane loads its model is painted after the load.

    A signal handler that read the daemon during the first daemon read of the
    main code found no `idna` codec, and the error stopped the pane.
    """
    pane = panes.scoreboard_pane(monkeypatch)
    terminal = scoreboards.pseudo_terminal()
    load = _LoadWithScoreboard(pane, terminal)
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(os.close, terminal[0])
        cleanup.callback(os.close, terminal[1])
        cleanup.enter_context(contextlib.closing(load))
        assert pane.load(load)  # type: ignore[attr-defined]
        painted = scoreboards.read_until(terminal[0], panes.COMMAND_TEXT)

    assert not load.painted_in_load
    assert panes.COMMAND_TEXT in painted


class _LoadWithScoreboard:
    """Load the model, as a connect does, while a scoreboard client sends its terminal."""

    def __init__(self, pane: object, terminal: tuple[int, int]) -> None:
        self.pane = pane
        self.terminal = terminal
        self.connections: list[socket.socket] = []
        self.painted_in_load = ""

    def __call__(self) -> bool:
        """Send the terminal and its signal, and see what the terminal shows during the load.

        Returns:
            True: the load got a model.

        """
        self.connections.append(scoreboards.send_terminal(panes.SESSION, self.terminal[1]))
        self.pane.received()  # type: ignore[attr-defined]
        self.painted_in_load = scoreboards.read_until(self.terminal[0], panes.COMMAND_TEXT, QUIET_SECONDS)
        return True

    def close(self) -> None:
        """Close the connection of the scoreboard."""
        for connection in self.connections:
            connection.close()


def _frame() -> dict[str, object]:
    command = client_test_models.lead_pane_entry("1", "shell_started", {
        "shell_id": "sh-1", "command": {"text": FRAME_TEXT}, "execution": "foreground",
    })
    statistics = {"shell_command_count": 8}
    return {"actors": [{"actor_id": panes.LEAD, "statistics": statistics}], "entries": [command]}
