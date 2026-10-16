# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane rendering operations."""

from __future__ import annotations

import os
import shutil
import sys
from typing import TYPE_CHECKING, Protocol

import _extension_sections
import _handoff
import _pane_screen
import _render

if TYPE_CHECKING:
    from contextlib import ExitStack

    import _model
    import _pane_signals

FALLBACK_WIDTH = 80
FALLBACK_LINES = 24
# The pane wrote no picture yet.
NOTHING_WRITTEN = _pane_screen.NOTHING
# The shortest alarm of a scoreboard tick. A zero alarm is no alarm.
MINIMUM_TICK_SECONDS = 0.1


def terminal_width() -> int:
    """Return the current terminal width.

    Returns:
        The current terminal width.

    """
    return terminal_size().columns


def terminal_size() -> os.terminal_size:
    """Return the current terminal size, with at least one column and one line.

    Returns:
        The columns and the lines of the terminal.

    """
    size = shutil.get_terminal_size((FALLBACK_WIDTH, FALLBACK_LINES))
    return os.terminal_size((size.columns or FALLBACK_WIDTH, size.lines or FALLBACK_LINES))


def _kept_count(model: _model.SessionModel, width: int, widest: int, opened: frozenset[str], shown: int) -> int:
    """Count the feed items that a paint at the widest width with no expanded item shows.

    Returns:
        The count of this paint, or of a second paint at the widest width with each item collapsed.

    """
    if opened or width < widest:
        return _render.mirror_rows(model, widest).shown
    return shown


class _PaneRenderingContext(Protocol):
    kind: str
    session_id: str
    sections: _extension_sections.SectionCache
    model: _model.SessionModel
    width: int
    alarm: _pane_signals.Alarm
    _busy: bool
    _resized: bool
    _widest: int
    _opened: frozenset[str]
    _due: bool
    _publish_due: bool
    _written: _pane_screen.Written

    def paint(self) -> None:
        """Paint one complete terminal pane."""

    def _busy_state(self) -> ExitStack:
        """Keep the pane busy for one update."""

    def _copy_link(self, name: str) -> str:
        """Build a copy link."""

    def _view_link(self, entry_id: str) -> str:
        """Build a view link."""

    def _publish(self) -> None:
        """Publish copy targets."""

    def _picture(self) -> _pane_screen.Picture:
        """Build the current pane picture."""

    def _next_tick(self) -> float:
        """Return the seconds until the next scoreboard tick."""


class PaneRendering:
    """Provide terminal pane rendering operations."""

    def paint(self: _PaneRenderingContext) -> None:
        """Paint one complete terminal pane.

        A resize signal that comes during the paint paints the pane again at
        the new width. The pane writes only the rows that are not the rows on
        the screen, so a clock tick or a frame that changes nothing that the
        pane shows writes nothing. The paint shows each frame until now, so it
        sets the alarm to the next scoreboard tick, or to no alarm.
        """
        if self._busy:
            self._resized = True
            return
        with self._busy_state():
            self._resized = False
            size = terminal_size()
            self.width = size.columns
            text, written = _pane_screen.update(self._written, self._picture(), size)
            self._written = written
            if text:
                sys.stdout.write(text)
                sys.stdout.flush()
            if self._publish_due:
                self._publish_due = False
                self._publish()
            self._due = False
            self.alarm(self._next_tick())
        if self._resized:
            self.paint()

    def shows_whole_feed(self: _PaneRenderingContext, model: _model.SessionModel) -> bool:
        """Tell whether a paint of the model shows each item of its feed.

        The paint is at the widest width with no expanded item, because that
        paint shows the most items. The scoreboard shows no feed item.

        Returns:
            True if the mirror paint reaches the oldest item of the model.

        """
        if self.kind != "mirror":
            return False
        widest = max(self._widest, terminal_width())
        shown = _render.mirror_rows(model, widest).shown
        return shown == len(list(model.feed()))

    def _picture(self: _PaneRenderingContext) -> _pane_screen.Picture:
        if self.kind == "mirror":
            painted = _render.mirror_rows(
                self.model,
                self.width,
                copy=self._copy_link,
                view=self._view_link,
                opened=self._opened,
            )
            # A pane keeps only the feed that its widest paint shows, so it does not
            # grow with the session. A narrow paint, or a paint with an expanded
            # item, shows fewer items, and the pane must show them again when it
            # gets wide or the item collapses. The count comes from the feed of
            # now: a count from an older wide paint is too small when the feed
            # changed in a narrow period.
            self._widest = max(self._widest, self.width)
            kept = _kept_count(self.model, self.width, self._widest, self._opened, painted.shown)
            self.model.keep_newest(max(painted.shown, kept))
            sections = _extension_sections.mirror_rows(self.sections.current(self.width), self.width)
            rows = _render.mirror_screen(painted.rows, self.width, sections)
            return _pane_screen.Picture(rows, _render.MIRROR_HEADER_ROWS)
        # The scoreboard shows no feed item, so it keeps none.
        self.model.keep_newest(0)
        chips = _extension_sections.score_chips(self.sections.current(self.width))
        return _pane_screen.Picture(_render.scoreboard(self.model, self.width, chips))

    def _copy_link(self: _PaneRenderingContext, name: str) -> str:
        return _render.COPY_SCHEME % (self.session_id, self.kind, name)

    def _view_link(self: _PaneRenderingContext, entry_id: str) -> str:
        return _render.VIEW_SCHEME % (self.session_id, self.kind, entry_id)

    def _next_tick(self: _PaneRenderingContext) -> float:
        """Return the seconds until the scoreboard can show another picture without a frame.

        Then its clock shows another time, or its sections are old. When the
        lead does not work, the clock does not run, and the scoreboard sleeps
        until its sections are old. The mirror paints only for a frame, a
        resize or a click, so it has no tick.

        Returns:
            The seconds, or zero for no tick.

        """
        if self.kind != "scoreboard":
            return 0
        delay = self.sections.refresh_in()
        clock = _render.clock_change_in(self.model)
        if clock is not None:
            delay = min(delay, clock)
        return max(delay, MINIMUM_TICK_SECONDS)

    def _publish(self: _PaneRenderingContext) -> None:
        """Publish the copy targets of the model for a click handler that woke the pane.

        The pane writes them only when a click asks. A busy mirror wrote the
        pane document at each paint, about 1 MB each second. Only the pane that
        holds the lock writes the pane document. A second pane of the session
        must not put its pid there, because `wake` signals that pid after it
        finds the lock held. The scoreboard has no copy link.
        """
        if not _handoff.holds():
            return
        targets = _render.copy_targets(self.model) if self.kind == "mirror" else _handoff.NO_TARGETS
        _handoff.publish(self.session_id, self.kind, targets)
