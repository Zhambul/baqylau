# Copyright (c) 2026 Zhambyl Yermagambet
"""Write a pane picture to the terminal: only the rows that changed, or the whole picture.

A busy mirror wrote its whole picture at each paint: up to 4,800 rows, about
370 KB, and kitty parsed and drew all of it. Most paints change only the rows
at the bottom. Thus a paint moves the cursor to the first changed row on the
screen, erases from there to the end, and writes the new rows from there. A
row that the pane writes below the last line of the screen scrolls the screen,
and the terminal moves the top line into its scrollback, as in a whole paint.

The terminal must then show the same screen as a whole paint. The pane cannot
change a row in the scrollback. Thus a paint is a whole paint when a row in the
scrollback changed, or when the picture got shorter and fills the screen,
because the terminal cannot move rows from the scrollback back to the screen.

When the mirror is full, a new row at the bottom pushes the oldest row out of
the top of the picture. The pane cannot remove that row from the scrollback, so
it stays above the rows of the picture. These rows are older rows of the feed,
in their order. The screen and each row of the scrollback that the picture
holds stay the same as in a whole paint.
"""

from __future__ import annotations

import contextlib
import itertools
import operator
import os
from dataclasses import dataclass

import _render

# Each row takes one line of the screen, also when the terminal measures a
# character wider than the pane does. Then the row at a screen line is the row
# that the pane thinks is there.
NO_WRAP = "\033[?7l"
MOVE_TO_ROW = "\033[%dH"
ERASE_BELOW = "\033[J"

# The rows of a picture, top first.
type Rows = tuple[str, ...]


@dataclass(frozen=True)
class Picture:
    """The rows of a pane picture, and its head.

    The head is the count of rows at the top of the picture that do not move:
    the header of the mirror. Rows leave the picture only below the head.
    """

    rows: Rows
    head: int = 0


@dataclass(frozen=True)
class Written:
    """What the terminal shows: the rows that the pane wrote last, and the size of the terminal then.

    `changed` counts the rows that the pane wrote in place after its last whole
    paint, and the old rows that it left in the scrollback above the picture.
    When the count gets more than the rows of the picture, the pane paints the
    whole picture again. Then the whole paints cost at most as much as the
    writes in place. The whole paint also removes the old rows from the
    scrollback, and it repairs the screen if a program or a key changed it.
    """

    rows: Rows = ()
    size: os.terminal_size | None = None
    changed: int = 0


# The pane wrote no picture, or it must paint the whole picture again.
NOTHING = Written()


def update(written: Written, picture: Picture, size: os.terminal_size) -> tuple[str, Written]:
    """Return the text that changes the terminal from the written picture to the new picture.

    Returns:
        The text to write, or empty text when the terminal shows the picture,
        and what the terminal shows after the text.

    """
    rows = picture.rows
    same_size = size == written.size
    if same_size and rows == written.rows:
        return "", written
    change = _Change.find(written.rows, picture, size.lines) if same_size else None
    if change is not None:
        changed = written.changed + change.cost(rows)
        if changed <= len(rows):
            return change.text(rows), Written(rows, size, changed)
    return NO_WRAP + _render.whole_screen(rows), Written(rows, size)


@dataclass(frozen=True)
class _Change:
    """One write in place."""

    # The first old row on the screen. Each row above it is in the scrollback.
    top: int
    # The first old row that the write changes.
    first: int
    # The old rows that left the top of the picture, and stay in the scrollback.
    dropped: int

    @classmethod
    def find(cls, old: Rows, picture: Picture, lines: int) -> _Change | None:
        """Find the first old row that a write in place must change.

        Returns:
            The change, or None when the pane must paint the whole picture.

        """
        top = max(0, len(old) - lines)
        aligned = _aligned(old, picture, top) if old and picture.rows else None
        if aligned is None:
            return None
        first, dropped = aligned
        # The end of the new rows, counted in old rows, and at most the old end.
        # When the old rows fill the screen, the terminal cannot move rows from
        # the scrollback back to a screen that gets shorter.
        end = min(len(picture.rows) + dropped, len(old))
        if end < len(old) and len(old) >= lines:
            return None
        # Write at least one row: then the cursor starts on a line of the
        # screen, and it stops at the end of the last row, as after a whole paint.
        return cls(top, min(first, end - 1), dropped)

    def cost(self, rows: Rows) -> int:
        """Count the rows that the write changes: the rows that it writes, and the dropped rows.

        Returns:
            The count of rows.

        """
        return len(rows) - self.first + 2 * self.dropped

    def text(self, rows: Rows) -> str:
        """Return the text that moves to the first changed row, erases to the end, and writes the new rows.

        Returns:
            The text of the write.

        """
        move = MOVE_TO_ROW % (self.first - self.top + 1)
        changed_rows = "\n".join(rows[self.first - self.dropped :])
        return f"{move}{ERASE_BELOW}{changed_rows}{_render.RESET}"


def _equal_rows(old: Rows, rows: Rows, old_start: int, start: int) -> int:
    """Count the equal rows of the old picture and the new picture from the two starts.

    Returns:
        The count of equal rows before the first row that is not equal.

    """
    shorter = min(len(old) - old_start, len(rows) - start)
    unequal = map(operator.ne, old[old_start:], rows[start:])
    return next(itertools.compress(range(shorter), unequal), shorter)


def _aligned(old: Rows, picture: Picture, top: int) -> tuple[int, int] | None:
    """Find the first old row that changed, and the old rows that left the picture before it.

    Rows can leave the picture only below its head. The new rows from the head
    must then be the next old rows to the top of the screen, because the pane
    cannot change the scrollback. At least one old row in the scrollback must
    agree.

    Returns:
        The first changed old row and the count of rows that left, or None when
        a row in the scrollback changed.

    """
    rows, head = picture.rows, picture.head
    first = _equal_rows(old, rows, 0, 0)
    if first >= top:
        return first, 0
    if first < head or head == len(rows):
        return None
    found = head
    with contextlib.suppress(ValueError):
        while found < top:
            found = old.index(rows[head], found + 1, top)
            if _agrees(old, rows, found, head, top):
                dropped = found - head
                return top + _equal_rows(old, rows, top, top - dropped), dropped
    return None


def _agrees(old: Rows, rows: Rows, found: int, first: int, top: int) -> bool:
    """Tell whether the new rows from the first row are the old rows from the found row to the top.

    The last row of the scrollback is a quick first check.

    Returns:
        True if the rows agree.

    """
    end = first + top - found
    if end > len(rows):
        return False
    if old[top - 1] != rows[end - 1]:
        return False
    return old[found:top] == rows[first:end]
