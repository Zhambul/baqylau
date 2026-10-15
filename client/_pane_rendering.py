# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide terminal pane rendering operations."""

from __future__ import annotations

import shutil
import sys
from typing import TYPE_CHECKING, Protocol

import _extension_sections
import _handoff
import _render

if TYPE_CHECKING:
    from contextlib import ExitStack

    import _model

FALLBACK_WIDTH = 80


def terminal_width() -> int:
    """Return the current terminal width.

    Returns:
        The current terminal width.

    """
    return shutil.get_terminal_size((FALLBACK_WIDTH, 24)).columns or FALLBACK_WIDTH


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
    _busy: bool
    _resized: bool
    _widest: int
    _opened: frozenset[str]
    _published: dict[str, str]
    _painted: str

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

    def _picture(self) -> str:
        """Build the current pane picture."""


class PaneRendering:
    """Provide terminal pane rendering operations."""

    def paint(self: _PaneRenderingContext) -> None:
        """Paint one complete terminal pane.

        A resize signal that comes during the paint paints the pane again at
        the new width. The pane writes a picture only when it is not the
        picture on the screen, so a clock tick or a frame that changes nothing
        that the pane shows writes nothing.
        """
        if self._busy:
            self._resized = True
            return
        with self._busy_state():
            self._resized = False
            self.width = terminal_width()
            picture = self._picture()
            if picture != self._painted:
                sys.stdout.write(picture)
                sys.stdout.flush()
                self._painted = picture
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

    def _picture(self: _PaneRenderingContext) -> str:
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
            picture = _render.mirror_screen(painted.rows, self.width, sections)
            self._publish()
            return picture
        # The scoreboard shows no feed item, so it keeps none.
        self.model.keep_newest(0)
        chips = _extension_sections.score_chips(self.sections.current(self.width))
        return _render.scoreboard(self.model, self.width, chips)

    def _copy_link(self: _PaneRenderingContext, name: str) -> str:
        return _render.COPY_SCHEME % (self.session_id, self.kind, name)

    def _view_link(self: _PaneRenderingContext, entry_id: str) -> str:
        return _render.VIEW_SCHEME % (self.session_id, self.kind, entry_id)

    def _publish(self: _PaneRenderingContext) -> None:
        """Publish current copy targets for click handlers.

        Only the pane that holds the lock writes the pane document. A second
        pane of the session must not put its pid there, because `wake` signals
        that pid after it finds the lock held.
        """
        targets = _render.copy_targets(self.model)
        if targets != self._published and _handoff.holds():
            _handoff.publish(self.session_id, self.kind, targets)
            self._published = dict(targets)
