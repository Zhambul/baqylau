# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane state-update operations."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Protocol

import _model

if TYPE_CHECKING:
    from collections.abc import Callable

    import _pane_signals

# A burst of stream frames paints once. The first frame of a burst starts this
# delay, and the paint at its end shows each frame that came in the delay.
PAINT_DELAY_SECONDS = 0.1


class _PaneStateContext(Protocol):
    model: _model.SessionModel
    alarm: _pane_signals.Alarm
    _busy: bool
    _repaint: bool
    _frames_due: bool

    def paint_due(self) -> None:
        """Paint each view that is due."""

    def paint_soon(self) -> None:
        """Paint the pane after a short delay."""

    def deferred_repaint(self) -> None:
        """Paint what a signal asked for during an update."""

    def _busy_state(self) -> contextlib.ExitStack:
        """Keep the pane busy for one update."""


class PaneState:
    """Provide terminal pane state-update operations."""

    def apply(self: _PaneStateContext, event: str, event_payload: str) -> None:
        """Apply one event, and paint the new state soon."""
        with self._busy_state():
            if event == "sessionData":
                self.model.apply_frame(_model.StreamFrameDocument.model_validate_json(event_payload))
        self.paint_soon()

    def paint_soon(self: _PaneStateContext) -> None:
        """Paint at the end of a short delay, so that a burst of frames paints once.

        The delay uses the alarm, also when the alarm waits for a scoreboard
        tick: the paint of the burst paints the scoreboard too, and it sets
        the next tick.
        """
        if self._frames_due:
            return
        self._frames_due = True
        self.alarm(PAINT_DELAY_SECONDS)

    def deferred_repaint(self: _PaneStateContext) -> None:
        """Paint what a signal asked for during an update."""
        if self._repaint:
            self.paint_due()

    def load(self: _PaneStateContext, connect: Callable[[], bool]) -> bool:
        """Load a new model, and after the load paint what a signal asked for during it.

        A signal handler paints, and a paint can read the daemon. The first
        read of the daemon imports the `idna` codec. A handler that read the
        daemon during that import found no codec (LookupError), and the error
        stopped the pane. The scoreboard client connects while the pane loads
        its first model, so its signal comes then.

        Returns:
            True if the pane loaded a model.

        """
        with self._busy_state():
            loaded = connect()
        self.deferred_repaint()
        return loaded

    def _busy_state(self: _PaneStateContext) -> contextlib.ExitStack:
        """Keep the pane busy for one state update.

        Returns:
            A cleanup context that clears the busy flag when the update ends.

        """
        self._busy = True
        cleanup = contextlib.ExitStack()
        cleanup.callback(setattr, self, "_busy", False)  # noqa: FBT003 -- setattr only accepts positional arguments.
        return cleanup
