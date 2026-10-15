# Copyright (c) 2026 Zhambyl Yermagambet
"""While a scoreboard connects again, it keeps painting the last session it had.

The pane made a new empty model at the start of each connect, and the clock
tick painted it while the daemon did not answer: no session, "0 cmds", "0s".
"""

from __future__ import annotations

import re
import types
from typing import TYPE_CHECKING

import pytest

from tests import test_client_loading

if TYPE_CHECKING:
    from collections.abc import Callable

ANSI = re.compile(r"\x1b\[[0-9;]*m|\x1b\[H|\x1b\[2J|\x1b\[3J")
CLEAR = "\x1b[H\x1b[2J\x1b[3J"
SIGWINCH = 28
SIGALRM = 14
SLEEPS_BEFORE_STOP = 2
COMMAND_COUNT = 7


class _StopError(Exception):
    """End the pane loop in the test."""


class _FirstConnectOnly:
    """Load a session at the first connect, then fail as a daemon that restarts."""

    def __init__(self) -> None:
        self.connects = 0

    def __call__(self, pane: types.SimpleNamespace, _host: str, _port: int, _session_id: str) -> bool:
        self.connects += 1
        if self.connects > 1:
            return False
        model = test_client_loading.load_shared("_model").SessionModel()
        model.apply_snapshot({
            "cursor": 3,
            "session": {"session_id": "session-one", "lead_actor_id": "lead"},
            "actors": [{"actor_id": "lead", "statistics": {"shell_command_count": COMMAND_COUNT}}],
        })
        pane.model = model
        return True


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


def _patch_pane_loop(monkeypatch: pytest.MonkeyPatch, sleep: _TickingSleep) -> None:
    pane_module = test_client_loading.load_shared("terminal_pane")
    connection = test_client_loading.load_shared("_pane_connection")
    monkeypatch.setattr(pane_module, "signal", types.SimpleNamespace(
        SIGWINCH=SIGWINCH, SIGALRM=SIGALRM, ITIMER_REAL=0,
        signal=sleep.handlers.__setitem__, setitimer=lambda *_arguments: None,
    ))
    monkeypatch.setattr(pane_module, "time", types.SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(connection, "connect", _FirstConnectOnly())
    monkeypatch.setattr(connection, "follow", lambda *_arguments: None)
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "hold", lambda *_arguments: True)
    reply = test_client_loading.load_shared("_model_terminal").PaneSectionsReply()
    sections = test_client_loading.load_shared("_extension_sections").SectionCache
    monkeypatch.setattr(sections, "current", lambda _self, _width: reply)


def test_scoreboard_keeps_session_on_reconnect(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A clock tick after a failed connect paints the session of the last connect.

    The pane writes only a changed picture, so each picture that it wrote must
    show the session.
    """
    _patch_pane_loop(monkeypatch, _TickingSleep())
    pane_module = test_client_loading.load_shared("terminal_pane")

    with pytest.raises(_StopError):
        pane_module._run_pane("127.0.0.1", 1, "session-one", "scoreboard")  # noqa: SLF001 -- Run the pane loop.

    written = capsys.readouterr().out.split(CLEAR)[1:]
    pictures = [ANSI.sub("", picture) for picture in written]
    assert pictures
    assert all("session-one" in painted for painted in pictures)
    assert all(f"{COMMAND_COUNT} cmds" in painted for painted in pictures)
