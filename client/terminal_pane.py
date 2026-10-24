#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Paint one session: the mirror in this terminal pane, and the scoreboard in its window.

The scoreboard window runs `terminal_scoreboard.py`, which sends its terminal
to this process (`_pane_scoreboards.py`). Thus one model and one daemon stream
serve both views.
"""

import functools
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _extension_sections
import _handoff
import _handoff_paths
import _pane
import _pane_connection
import _pane_signals

RECONNECT_DELAY_SECONDS = 2.0
PANE_ARGUMENT_COUNT = 3


def main(arguments: list[str]) -> None:
    """Run the command."""
    host, port, session_id = _arguments(arguments)
    _run_pane(host, port, session_id)


def _arguments(arguments: list[str]) -> tuple[str, int, str]:
    if len(arguments) != PANE_ARGUMENT_COUNT:
        sys.exit("usage: terminal_pane.py HOST PORT SESSION_ID")
    host, port_text, session_id = arguments
    return host, int(port_text), session_id


def _run_pane(host: str, port: int, session_id: str) -> None:
    # One pane for the life of the process: a connect replaces its model only
    # when the new model is complete, so the pane shows the last session while
    # it connects again.
    sections = functools.partial(_extension_sections.SectionCache, host, port, session_id)
    pane = _pane.Pane(session_id, sections, _alarm)
    connect = functools.partial(_pane_connection.connect, pane, host, port, session_id)
    _handle_signals(pane)
    while True:
        # Only the pane that holds the lock gets the scoreboard terminals: a
        # second mirror of the session does not take the socket.
        if _handoff.hold(session_id, _pane_signals.MIRROR_KIND):
            pane.scoreboards.listen(_handoff_paths.handoff_paths.socket_path(session_id))
        try:
            if pane.load(connect):
                # A program can write to the terminal while the pane connects again.
                pane.paint_whole()
                _pane_connection.follow(pane, host, port, session_id)
        except (OSError, ValueError):
            time.sleep(RECONNECT_DELAY_SECONDS)
            continue
        time.sleep(RECONNECT_DELAY_SECONDS)


def _handle_signals(pane: _pane.Pane) -> None:
    """Quiet the keys of the terminal, and give each signal of the pane to its handler."""
    _pane_signals.quiet_input(sys.stdin)
    signal.signal(signal.SIGWINCH, pane.resized)
    signal.signal(_handoff.REPAINT_SIGNAL, pane.woken)
    signal.signal(signal.SIGALRM, pane.ticked)
    signal.signal(signal.SIGIO, pane.received)


def _alarm(seconds: float) -> None:
    """Send this process one SIGALRM after the seconds; zero seconds stops the alarm."""
    signal.setitimer(signal.ITIMER_REAL, seconds)


if __name__ == "__main__":
    main(sys.argv[1:])
