# Copyright (c) 2026 Zhambyl Yermagambet
"""While the pane connects again, its scoreboard keeps painting the last session it had.

The pane made a new empty model at the start of each connect, and the clock
tick painted it while the daemon did not answer: no session, "0 cmds", "0s".
"""

from __future__ import annotations

import contextlib
import os
import re
import types
from typing import TYPE_CHECKING

import pytest

from tests import client_test_scoreboards as scoreboards, test_client_loading

if TYPE_CHECKING:
    import socket
    from collections.abc import Callable, Iterator

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
SIGWINCH = 28
SIGALRM = 14
SIGIO = 23
SLEEPS_BEFORE_STOP = 2
COMMAND_COUNT = 7
SESSION = "session-one"
DRAIN_SECONDS = 0.3
EMPTY_COUNT = "0 cmds"
COMMAND_TEXT = f"{COMMAND_COUNT} cmds"


class _StopError(Exception):
    """End the pane loop in the test."""


class _FirstConnectOnly:
    """Load a session at the first connect, then fail as a daemon that restarts.

    The scoreboard client connects during the first connect.
    """

    def __init__(self, writer: int) -> None:
        self.connects = 0
        self.writer = writer
        self.connections: list[socket.socket] = []

    def __call__(self, pane: types.SimpleNamespace, _host: str, _port: int, _session_id: str) -> bool:
        self.connects += 1
        if self.connects > 1:
            return False
        self.connections.append(scoreboards.send_terminal(SESSION, self.writer))
        pane.received()
        model = test_client_loading.load_shared("_model").SessionModel()
        model.apply_snapshot({
            "cursor": 3,
            "session": {"session_id": SESSION, "lead_actor_id": "lead"},
            "actors": [{"actor_id": "lead", "statistics": {"shell_command_count": COMMAND_COUNT}}],
        })
        pane.model = model
        return True

    def close(self) -> None:
        """Close the connection of the scoreboard."""
        for connection in self.connections:
            connection.close()


class _TickingSleep:
    """Tick the clock once during each wait, and stop the loop after the second wait."""

    def __init__(self) -> None:
        self.handlers: dict[int, Callable[[], None]] = {}
        self.sleeps = 0

    def __call__(self, _seconds: float) -> None:
        self.sleeps += 1
        self.handlers[SIGALRM]()
        if self.sleeps == SLEEPS_BEFORE_STOP:
            raise _StopError


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket and the lock of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


def _run_pane_loop(monkeypatch: pytest.MonkeyPatch, sleep: _TickingSleep, connect: _FirstConnectOnly) -> None:
    """Run the pane loop with ticks in its waits, with no signal handler, until the loop stops."""
    pane_module = test_client_loading.load_shared("terminal_pane")
    connection = test_client_loading.load_shared("_pane_connection")
    monkeypatch.setattr(pane_module, "signal", types.SimpleNamespace(
        SIGWINCH=SIGWINCH, SIGALRM=SIGALRM, SIGIO=SIGIO, ITIMER_REAL=0,
        signal=sleep.handlers.__setitem__, setitimer=lambda *_arguments: None,
    ))
    monkeypatch.setattr(pane_module, "time", types.SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(connection, "connect", connect)
    monkeypatch.setattr(connection, "follow", lambda *_arguments: None)
    reply = test_client_loading.load_shared("_model_terminal").PaneSectionsReply()
    sections = test_client_loading.load_shared("_extension_sections").SectionCache
    monkeypatch.setattr(sections, "current", lambda _self, _width: reply)
    with pytest.raises(_StopError):
        pane_module._run_pane("127.0.0.1", 1, SESSION)  # noqa: SLF001 -- Run the pane loop.


@pytest.mark.usefixtures("directory")
def test_scoreboard_keeps_session_on_reconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    """A clock tick after a failed connect paints the session of the last connect.

    The pane writes only a changed picture, so each picture that it wrote must
    show the session, and none may show the empty session.
    """
    terminal = scoreboards.pseudo_terminal()
    connect = _FirstConnectOnly(terminal[1])
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(os.close, terminal[0])
        cleanup.callback(os.close, terminal[1])
        cleanup.enter_context(contextlib.closing(connect))
        _run_pane_loop(monkeypatch, _TickingSleep(), connect)
        written = scoreboards.read_until(terminal[0], "\x00", DRAIN_SECONDS)

    pictures = _pictures(written)
    assert connect.connects == SLEEPS_BEFORE_STOP
    assert pictures
    assert all(SESSION in painted and COMMAND_TEXT in painted for painted in pictures)
    assert EMPTY_COUNT not in written


def _pictures(written: str) -> list[str]:
    """Split the text of a terminal into its whole pictures, with no style.

    Returns:
        The text of each picture.

    """
    pictures = written.split(scoreboards.WHOLE_PAINT)[1:]
    return [ANSI.sub("", picture) for picture in pictures]
