# Copyright (c) 2026 Zhambyl Yermagambet
"""Split terminal mirror rendering."""

from __future__ import annotations

import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING

from _render_blocks import (
    _block,
    _BlockContent,
)
from _render_numbers import duration
from _render_styles import (
    DIM,
    FAILURE,
    SUCCESS,
    TEXT,
    Color,
    Links,
    Span,
)
from _render_tasks import (
    _label,
    _shell_marker,
)

if TYPE_CHECKING:
    from _model import (
        ShellFold,
    )

# A pane keeps the rows of each command block at the last two widths that it
# painted: its width, and the widest width that it measures with.
PAINTED_WIDTHS = 2


@dataclass(frozen=True)
class _ShellPaint:
    """Each value that the rows of one command block show: equal values paint equal rows."""

    shell_id: str
    marker: str
    color: Color
    heading: str
    command: str
    output: str
    status: str
    state: str | None
    exit_code: int | None
    started_at: float
    finished_at: float | None
    running: bool
    width: int
    copy: Links

    @classmethod
    def of(cls, fold: ShellFold, copy: Links, width: int, *, running: bool) -> _ShellPaint:
        """Take the values that the block of the fold shows now.

        Returns:
            The values of one paint of the block.

        """
        marker, color, heading = _shell_marker(fold)
        return cls(
            fold.shell_id, marker, color, heading, fold.command, fold.output, fold.status, fold.state,
            fold.exit_code, fold.started_at, fold.finished_at, running, width, copy,
        )

    def found_in(self, kept: _Blocks) -> tuple[str, ...] | None:
        """Return the rows of an equal paint.

        Returns:
            The rows, or None when no kept paint is equal.

        """
        return next((block.rows for block in kept if block.paint == self), None)

    def kept_with(self, kept: _Blocks, rows: tuple[str, ...]) -> _Blocks:
        """Keep the rows of this paint, and the rows of one paint at another width.

        Returns:
            The paints to keep for the block.

        """
        others = [block for block in kept if block.paint.width != self.width]
        return (*others[1 - PAINTED_WIDTHS :], _PaintedBlock(self, rows))

    def elapsed(self) -> str:
        """Return the run time of a finished command.

        Returns:
            The run time, or empty text before the command finished.

        """
        if self.finished_at is None:
            return ""
        return duration(max(0, self.finished_at - self.started_at))


@dataclass(frozen=True)
class _PaintedBlock:
    """The rows of one paint of a command block."""

    paint: _ShellPaint
    rows: tuple[str, ...]


# The last paints of each command block that is in a model, one for each width.
# A paint shows each block of the feed again, and to paint the blocks again was
# most of the CPU of a busy mirror. A block that shows the same values uses its
# rows again. A block that leaves the model leaves this memory too.
type _Blocks = tuple[_PaintedBlock, ...]
_PAINTED: weakref.WeakKeyDictionary[ShellFold, _Blocks] = weakref.WeakKeyDictionary()


def _shell_rows(
    fold: ShellFold,
    copy: Links,
    width: int,
    *,
    running: bool,
) -> list[str]:
    paint = _ShellPaint.of(fold, copy, width, running=running)
    kept = _PAINTED.get(fold, ())
    rows = paint.found_in(kept)
    if rows is None:
        rows = tuple(_painted_rows(paint))
        _PAINTED[fold] = paint.kept_with(kept, rows)
    return list(rows)


def _painted_rows(paint: _ShellPaint) -> list[str]:
    finish = _shell_finish(paint)
    links = []
    if paint.command:
        links.append(_copy_span(paint.copy, paint.shell_id, "cmd", "⧉cmd"))
    if paint.output or paint.status:
        links.append(_copy_span(paint.copy, paint.shell_id, "out", "⧉out"))
    return _block(
        f"{paint.marker} {paint.heading}",
        paint.color,
        _BlockContent(paint.command, paint.output, paint.status, finish, links),
        paint.width,
    )


def _copy_span(copy: Links, subject_id: str, part: str, label: str) -> Span:
    target = copy_target(subject_id, part)
    return Span(label, DIM, link=copy(target))


def _shell_finish(paint: _ShellPaint) -> list[Span] | None:
    if not paint.running and paint.state is not None:
        elapsed = paint.elapsed()
        if paint.state == "succeeded":
            text = "■ finished"
            finish_color = TEXT if paint.heading == "foreground" else SUCCESS
        else:
            text = f"■ {paint.state}"
            if paint.exit_code:
                text = f"{text} (exit {int(paint.exit_code)})"
            finish_color = FAILURE
        if elapsed:
            text = f"{text} · {elapsed}"
        return _label(text, finish_color)
    return None


def copy_target(shell_id: str, half: str) -> str:
    """Return the copy target.

    The name a copy link carries, and the key the pane publishes it under.

        Two halves per command because they are two things a person copies: what was
        RUN and what came BACK. They were two content references before and they are
        two names now; nothing else changed.

    Returns:
        Copy target.

    """
    return f"sh:{shell_id}:{half}"
