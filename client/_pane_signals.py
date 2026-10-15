# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane signal operations."""

from __future__ import annotations

import signal
from typing import TYPE_CHECKING, Protocol

import _handoff

if TYPE_CHECKING:
    import types

# A burst of stream frames paints once. The first frame of a burst starts this
# delay, and the paint at its end shows each frame that came in the delay.
PAINT_DELAY_SECONDS = 0.1


class _PaneSignalsContext(Protocol):
    kind: str
    session_id: str
    clock_seconds: float
    _opened: frozenset[str]
    _due: bool
    _painted: str

    def paint(self) -> None:
        """Paint the pane."""


class PaneSignals:
    """Provide terminal pane signal operations."""

    def paint_soon(self: _PaneSignalsContext) -> None:
        """Paint at the end of a short delay, so that a burst of frames paints once.

        The delay uses the timer of the scoreboard clock: the clock ticks again
        one tick after the paint.
        """
        if self._due:
            return
        self._due = True
        signal.setitimer(signal.ITIMER_REAL, PAINT_DELAY_SECONDS, self.clock_seconds)

    def ticked(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the frames of the delay, or the changed scoreboard clock."""
        self._due = False
        self.paint()

    def expanded(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Reload expanded item state and paint."""
        self._opened = _handoff.opened(self.session_id, self.kind)
        self.paint()

    def resized(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the resized terminal, also when the picture is the same.

        The terminal can change its screen when it resizes.
        """
        self._painted = ""
        self.paint()
