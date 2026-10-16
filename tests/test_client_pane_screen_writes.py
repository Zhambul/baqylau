# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane writes only the changed rows, and the terminal shows the same screen as after a whole paint.

A busy mirror wrote its whole picture at each paint: up to 4,800 rows, about
370 KB, about 2 MB each second into kitty. The pane now moves the cursor to
the first changed row and writes the rows from there. A virtual terminal gets
the written text, and a second virtual terminal gets a whole paint of each
picture. The two screens must be equal, and the scrollback must hold the same
rows, after many random changes.
"""

from __future__ import annotations

import operator
import os
import random
from dataclasses import dataclass

import pyte
import pytest

from tests import test_client_loading

SCREEN = test_client_loading.load_shared("_pane_screen")
RENDER = test_client_loading.load_shared("_render")
COLUMNS = 24
LINES = 6
SIZE = os.terminal_size((COLUMNS, LINES))
WIDER_SIZE = os.terminal_size((COLUMNS + 1, LINES))
CELL_FIELDS = operator.attrgetter("data", "fg", "bg", "bold")
HISTORY_LINES = 10_000
# The body rows that the picture keeps, as the mirror keeps its scrollback rows.
LIMIT = 30
HEADER = "\x1b[38;2;128;128;128m HEADER \x1b[0m"
STEPS = 300
SEEDS = range(6)
MOST_CHANGED_ROWS = 8
COLORS = ("38;2;97;175;239", "38;2;224;108;117", "1")
BLANK_SHARE = 0.2
PLAIN_SHARE = 0.6
FULL_LIMIT = 4800
FULL_SIZE = os.terminal_size((COLUMNS, 48))
NEW_ROWS = ("new 0", "new 1", "new 2")
# The last old row, and the new rows.
REWRITTEN_ROWS = "\n".join(("row 4799", *NEW_ROWS))

type Cells = tuple[object, ...]


@dataclass(frozen=True)
class _View:
    """What a virtual terminal shows."""

    lines: tuple[Cells, ...]
    history: tuple[Cells, ...]
    cursor: tuple[int, int]


class _Terminal:
    """A virtual terminal with a scrollback."""

    def __init__(self) -> None:
        """Make an empty terminal."""
        self.screen = pyte.HistoryScreen(COLUMNS, LINES, history=HISTORY_LINES, ratio=0.5)
        # The terminal driver changes each line feed to a carriage return and a line feed.
        self.screen.set_mode(pyte.modes.LNM)
        self.stream = pyte.Stream(self.screen)

    def view(self) -> _View:
        """Return the lines of the screen, the lines of the scrollback, and the cursor.

        Returns:
            Each cell with its colors and weight.

        """
        lines = tuple(map(self._line, range(LINES)))
        history = tuple(map(self._cells, self.screen.history.top))
        cursor = self.screen.cursor
        return _View(lines, history, (cursor.x, cursor.y))

    def _line(self, row: int) -> Cells:
        return self._cells(self.screen.buffer[row])

    def _cells(self, line: dict[int, pyte.screens.Char]) -> Cells:
        return tuple(CELL_FIELDS(line[column]) for column in range(COLUMNS))


class _Run:
    """One run of random changes: the state of the pane, and the terminal that gets the written text."""

    def __init__(self, seed: int) -> None:
        """Start with no picture."""
        self.generator = random.Random(seed)  # noqa: S311 -- A seeded generator makes the same changes again.
        self.terminal = _Terminal()
        self.written = SCREEN.NOTHING
        self.body: list[str] = []
        self.in_place = 0

    def step(self) -> tuple[str, ...]:
        """Change the picture, and write the change to the terminal.

        Returns:
            The rows of the new picture.

        """
        self.body = self._next_body()
        rows = (HEADER, *self.body)
        picture = SCREEN.Picture(rows, 1)
        text, written = SCREEN.update(self.written, picture, SIZE)
        self.written = written
        self.terminal.stream.feed(text)
        self.in_place += bool(text) and not text.startswith(SCREEN.NO_WRAP)
        return rows

    def _next_body(self) -> list[str]:
        """Change some rows: at the bottom most of the time, as in a busy mirror, and at times in the middle.

        Then the oldest rows leave the top, below the header.

        Returns:
            The new body rows.

        """
        count = self.generator.randint(1, MOST_CHANGED_ROWS)
        start, stop = self._span(count)
        changed = self.body[:start]
        changed.extend(self._rows(count))
        changed.extend(self.body[stop:])
        return changed[-LIMIT:]

    def _span(self, count: int) -> tuple[int, int]:
        """Choose the rows to change: the end, the bottom rows, or rows anywhere.

        Returns:
            The first row to change and the row after the last.

        """
        size = len(self.body)
        anywhere = self.generator.randint(0, size)
        bottom = max(0, size - count)
        start = self.generator.choice((size, bottom, anywhere))
        end = min(size, start + count)
        return start, self.generator.choice((start, end))

    def _rows(self, count: int) -> list[str]:
        added = self.generator.choice((0, count))
        return [self._row() for _ in range(added)]

    def _row(self) -> str:
        share = self.generator.random()
        if share < BLANK_SHARE:
            # Blank rows repeat, as between the blocks of the mirror.
            return ""
        length = self.generator.randint(1, COLUMNS)
        text = "".join(self.generator.choices("ab ", k=length))
        if share < PLAIN_SHARE:
            return text
        color = self.generator.choice(COLORS)
        return f"\x1b[{color}m{text}\x1b[0m"


def _assert_whole_paint(terminal: _Terminal, rows: tuple[str, ...]) -> None:
    """Compare the terminal with a terminal that got a whole paint of the rows."""
    whole = _Terminal()
    whole.stream.feed(RENDER.whole_screen(rows))
    seen = whole.view()
    shown = terminal.view()
    assert (shown.lines, shown.cursor) == (seen.lines, seen.cursor)
    # Rows that left the top of the picture can stay between the header and the rows of the picture.
    kept = len(shown.history) - len(seen.history)
    assert shown.history[:1] == seen.history[:1]
    assert shown.history[kept + 1 :] == seen.history[1:]
    assert kept <= len(rows)


@pytest.mark.parametrize("seed", SEEDS)
def test_writes_in_place_show_the_whole_paint(seed: int) -> None:
    """After each random change, the screen and the cursor are the screen and the cursor of a whole paint.

    The scrollback holds each row of the whole paint. Rows that left the top
    of the picture can stay between the header and the rows of the picture.
    """
    run = _Run(seed)
    for _ in range(STEPS):
        _assert_whole_paint(run.terminal, run.step())
    assert run.in_place > STEPS // 4


def test_full_mirror_writes_only_the_new_rows() -> None:
    """New rows at the bottom of a full mirror push its oldest rows out, and the pane writes only the new rows."""
    body = [f"row {index}" for index in range(FULL_LIMIT)]
    picture = SCREEN.Picture((HEADER, *body), 1)
    written = SCREEN.update(SCREEN.NOTHING, picture, FULL_SIZE)[1]
    body = [*body, *NEW_ROWS][-FULL_LIMIT:]
    picture = SCREEN.Picture((HEADER, *body), 1)

    text, written = SCREEN.update(written, picture, FULL_SIZE)

    # The text writes the last old row again and the new rows, at the last line of the screen.
    assert text == f"\x1b[48H\x1b[J{REWRITTEN_ROWS}\x1b[0m"
    assert written.changed == 2 * len(NEW_ROWS) + 1


def test_new_size_paints_the_whole_picture() -> None:
    """A terminal of another size gets the whole picture: it can change its screen when it resizes."""
    picture = SCREEN.Picture((HEADER, "one", "two"), 1)
    written = SCREEN.update(SCREEN.NOTHING, picture, SIZE)[1]

    same = SCREEN.update(written, picture, SIZE)[0]
    resized = SCREEN.update(written, picture, WIDER_SIZE)[0]

    assert not same
    assert resized.startswith(f"{SCREEN.NO_WRAP}\x1b[H\x1b[2J\x1b[3J")
