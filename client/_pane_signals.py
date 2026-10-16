# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane signal and key operations."""

from __future__ import annotations

import sys
import termios
from typing import TYPE_CHECKING, Protocol

import _handoff
import _pane_screen

if TYPE_CHECKING:
    import types
    from collections.abc import Callable

# A burst of stream frames paints once. The first frame of a burst starts this
# delay, and the paint at its end shows each frame that came in the delay.
PAINT_DELAY_SECONDS = 0.1
# One SIGALRM after the seconds; zero seconds stops the alarm.
type Alarm = Callable[[float], None]
# The index of the local modes in the terminal attributes.
LOCAL_MODES = 3


def no_alarm(_seconds: float) -> None:
    """Set no alarm: a pane that the pane program did not make has no SIGALRM handler."""


def quiet_input() -> None:
    """Do not show the keys that a person types in the pane.

    The terminal shows a typed key at the cursor, and a line feed moves each
    row up one line. Then the rows that the pane writes in place go to the
    wrong lines. The pane reads no key.
    """
    if not sys.stdin.isatty():
        return
    attributes = termios.tcgetattr(sys.stdin)
    attributes[LOCAL_MODES] &= ~termios.ECHO
    termios.tcsetattr(sys.stdin, termios.TCSANOW, attributes)


class _PaneSignalsContext(Protocol):
    kind: str
    session_id: str
    alarm: Alarm
    _opened: frozenset[str]
    _due: bool
    _publish_due: bool
    _written: _pane_screen.Written

    def paint(self) -> None:
        """Paint the pane."""

    def paint_whole(self) -> None:
        """Paint the whole picture of the pane."""


class PaneSignals:
    """Provide terminal pane signal operations."""

    def paint_soon(self: _PaneSignalsContext) -> None:
        """Paint at the end of a short delay, so that a burst of frames paints once.

        The delay uses the alarm. Each paint sets the next alarm again: the
        next scoreboard tick, or no alarm.
        """
        if self._due:
            return
        self._due = True
        self.alarm(PAINT_DELAY_SECONDS)

    def ticked(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the frames of the delay, or the changed scoreboard."""
        self._due = False
        self.paint()

    def woken(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Read the expanded items again, paint, and write the copy targets.

        A click handler wakes the pane. A copy click then reads the copy
        targets that this paint writes.
        """
        self._opened = _handoff.opened(self.session_id, self.kind)
        self._publish_due = True
        self.paint()

    def resized(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the whole resized terminal, also when the picture is the same.

        The terminal can change its screen when it resizes.
        """
        self.paint_whole()

    def paint_whole(self: _PaneSignalsContext) -> None:
        """Paint the whole picture, also when it is the picture on the screen.

        The terminal can change its screen when it resizes, and a program can
        write to the terminal while the pane connects again.
        """
        self._written = _pane_screen.NOTHING
        self.paint()
