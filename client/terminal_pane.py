#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Paint one session mirror or scoreboard in a terminal pane."""

from __future__ import annotations

import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _extension_sections
import _handoff
import _model
import _pane_connection
import _pane_rendering
import _pane_signals
import _pane_state

RECONNECT_DELAY_SECONDS = 2.0
PANE_ARGUMENT_COUNT = 4


class Pane(_pane_rendering.PaneRendering, _pane_signals.PaneSignals, _pane_state.PaneState):
    """Hold state for one terminal-pane connection."""

    def __init__(
        self,
        kind: str,
        session_id: str,
        sections: _extension_sections.SectionCache,
        alarm: _pane_signals.Alarm = _pane_signals.no_alarm,
    ) -> None:
        """Initialize the object."""
        self.kind = kind
        self.session_id = session_id
        self.sections = sections
        # One SIGALRM after the seconds; zero seconds stops it. The alarm paints
        # a burst of frames once, and it ticks the scoreboard.
        self.alarm = alarm
        self.model = _model.SessionModel()
        self.width = _pane_rendering.terminal_width()
        self._busy = False
        self._resized = False
        self._widest = 0
        self._opened = _handoff.opened(session_id, kind)
        self._due = False
        self._publish_due = False
        self._written = _pane_rendering.NOTHING_WRITTEN


def main(arguments: list[str]) -> None:
    """Run the command."""
    host, port, session_id, kind = _arguments(arguments)
    _run_pane(host, port, session_id, kind)


def _arguments(arguments: list[str]) -> tuple[str, int, str, str]:
    if len(arguments) != PANE_ARGUMENT_COUNT:
        sys.exit("usage: terminal_pane.py HOST PORT SESSION_ID KIND")
    host, port_text, session_id, kind = arguments
    if kind not in {"mirror", "scoreboard"}:
        sys.exit(f"unknown pane kind: {kind}")
    return host, int(port_text), session_id, kind


def _run_pane(host: str, port: int, session_id: str, kind: str) -> None:
    # One pane for the life of the process: a connect replaces its model only
    # when the new model is complete, so the pane shows the last session while
    # it connects again.
    pane = Pane(kind, session_id, _extension_sections.SectionCache(host, port, session_id, kind), _alarm)
    _pane_signals.quiet_input()
    signal.signal(signal.SIGWINCH, pane.resized)
    signal.signal(_handoff.REPAINT_SIGNAL, pane.woken)
    signal.signal(signal.SIGALRM, pane.ticked)
    while True:
        _handoff.hold(session_id, kind)
        try:
            if _pane_connection.connect(pane, host, port, session_id):
                # A program can write to the terminal while the pane connects again.
                pane.paint_whole()
                _pane_connection.follow(pane, host, port, session_id)
        except (OSError, ValueError):
            time.sleep(RECONNECT_DELAY_SECONDS)
            continue
        time.sleep(RECONNECT_DELAY_SECONDS)


def _alarm(seconds: float) -> None:
    """Send this process one SIGALRM after the seconds; zero seconds stops the alarm."""
    signal.setitimer(signal.ITIMER_REAL, seconds)


if __name__ == "__main__":
    main(sys.argv[1:])
