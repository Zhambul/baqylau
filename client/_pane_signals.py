# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane signal operations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import _handoff

if TYPE_CHECKING:
    import types
    from collections.abc import Callable

# A burst of stream frames paints once. The first frame of a burst starts this
# delay, and the paint at its end shows each frame that came in the delay.
PAINT_DELAY_SECONDS = 0.1
# One SIGALRM after the seconds; zero seconds stops the alarm.
type Alarm = Callable[[float], None]


def no_alarm(_seconds: float) -> None:
    """Set no alarm: a pane that the pane program did not make has no SIGALRM handler."""


class _PaneSignalsContext(Protocol):
    kind: str
    session_id: str
    alarm: Alarm
    _opened: frozenset[str]
    _due: bool
    _publish_due: bool
    _painted: str

    def paint(self) -> None:
        """Paint the pane."""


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
        """Paint the resized terminal, also when the picture is the same.

        The terminal can change its screen when it resizes.
        """
        self._painted = ""
        self.paint()
