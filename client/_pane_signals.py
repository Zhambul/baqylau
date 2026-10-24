# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane signal and key operations.

The pane paints two views of one model: the mirror on its own terminal, and
the scoreboard on each terminal that a scoreboard program sent
(`_pane_scoreboards.py`). A signal handler records which view must paint, and
then paints what is due. A frame burst paints both views, a scoreboard tick
paints the scoreboard, a click wake paints the mirror, a resize paints the
whole mirror, and a resize byte paints the whole picture of its scoreboard.
"""

from __future__ import annotations

import contextlib
import termios
from typing import IO, TYPE_CHECKING, Protocol

import _handoff
import _render

if TYPE_CHECKING:
    import types
    from collections.abc import Callable

    import _model
    import _pane_scoreboards
    import _pane_screen

# One SIGALRM after the seconds; zero seconds stops the alarm.
type Alarm = Callable[[float], None]
# The index of the local modes in the terminal attributes.
LOCAL_MODES = 3
# The kind of the mirror in the handoff files and in its links.
MIRROR_KIND = "mirror"


def no_alarm(_seconds: float) -> None:
    """Set no alarm: a pane that the pane program did not make has no SIGALRM handler."""


def quiet_input(terminal: IO[str] | IO[bytes]) -> None:
    """Do not show the keys that a person types in the terminal of a pane view.

    The terminal shows a typed key at the cursor, and a line feed moves each
    row up one line. Then the rows that the pane writes in place go to the
    wrong lines. The pane reads no key.
    """
    if not terminal.isatty():
        return
    # A terminal that refuses the change shows the keys, and the pane goes on.
    with contextlib.suppress(termios.error):
        attributes = termios.tcgetattr(terminal)
        attributes[LOCAL_MODES] &= ~termios.ECHO
        termios.tcsetattr(terminal, termios.TCSANOW, attributes)


class _PaneSignalsContext(Protocol):
    session_id: str
    alarm: Alarm
    model: _model.SessionModel
    scoreboards: _pane_scoreboards.Scoreboards
    _busy: bool
    _repaint: bool
    _opened: frozenset[str]
    _frames_due: bool
    _mirror_due: bool
    _mirror_whole: bool
    _input_due: bool
    _publish_due: bool

    def paint(self) -> None:
        """Paint both views."""

    def paint_due(self) -> None:
        """Paint each view that is due."""

    def _busy_state(self) -> contextlib.ExitStack:
        """Keep the pane busy for one update."""

    def _paint_mirror(self) -> None:
        """Paint the mirror."""

    def _scoreboard_picture(self, sections: _pane_scoreboards.Sections, width: int) -> _pane_screen.Picture:
        """Build the scoreboard picture."""


class PaneSignals:
    """Provide terminal pane signal operations."""

    def ticked(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the frames of the delay in both views, or paint the scoreboard for its tick."""
        if self._frames_due:
            self._frames_due = False
            self._mirror_due = True
        self.scoreboards.tick()
        self.paint_due()

    def woken(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Read the expanded items again, paint the mirror, and write the copy targets.

        A click handler wakes the pane. A copy click then reads the copy
        targets that this paint writes.
        """
        self._opened = _handoff.opened(self.session_id, MIRROR_KIND)
        self._publish_due = True
        self._mirror_due = True
        self.paint_due()

    def resized(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Paint the whole resized mirror, also when the picture is the same.

        The terminal can change its screen when it resizes.
        """
        self._mirror_whole = True
        self._mirror_due = True
        self.paint_due()

    def received(self: _PaneSignalsContext, _signal_number: int = 0, _frame: types.FrameType | None = None) -> None:
        """Read the scoreboard connections: a new terminal, a resize, or an end (SIGIO)."""
        self._input_due = True
        self.paint_due()

    def paint_whole(self: _PaneSignalsContext) -> None:
        """Paint both views, and the whole mirror, also when it is the picture on the screen.

        A program can write to the terminal of the mirror while the pane
        connects again.
        """
        self._mirror_whole = True
        self.paint()

    def paint(self: _PaneSignalsContext) -> None:
        """Paint both views: the mirror and each scoreboard."""
        self._mirror_due = True
        self.scoreboards.tick()
        self.paint_due()

    def paint_due(self: _PaneSignalsContext) -> None:
        """Paint each view that is due.

        A signal that comes during the paint, or during an update of the
        model, makes the pane paint again when it is not busy. Each view
        writes only the rows that are not the rows on its screen, so a clock
        tick or a frame that changes nothing that the view shows writes
        nothing. A paint of the scoreboard sets the alarm to its next tick,
        but not while a burst of frames waits for its paint.
        """
        if self._busy:
            self._repaint = True
            return
        with self._busy_state():
            self._repaint = False
            if self._input_due:
                self._input_due = False
                self.scoreboards.receive()
            if self._mirror_due:
                self._mirror_due = False
                self._paint_mirror()
            if self.scoreboards.paint(self._scoreboard_picture) and not self._frames_due:
                self.alarm(self.scoreboards.next_tick(_render.clock_change_in(self.model)))
        if self._repaint:
            self.paint_due()
