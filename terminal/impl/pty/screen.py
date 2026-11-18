# Copyright (c) 2026 Zhambyl Yermagambet
"""A pyte screen that changes its height like a terminal.

pyte makes a screen shorter in a different way from a terminal. pyte removes
the extra lines from the top, and keeps the cursor at the same row number. A
terminal removes them from the bottom. It removes lines from the top only to
keep the cursor row on the screen, and the cursor moves up with its row.

A program that writes only the cells that changed does not always draw its
full frame again after a resize. It expects the frame where a terminal keeps
it. With the pyte behavior, its next changes went to rows that had moved: a
control made a 40-line window 20 lines taller and then shorter again, and
after that the screen showed the input box of the program 20 lines higher
than the program knew.
"""

import pyte


class TerminalScreen(pyte.Screen):
    """Represent a pyte screen that becomes shorter like a terminal."""

    def resize(self, lines: int | None = None, columns: int | None = None) -> None:
        """Change the screen size.

        A shorter screen keeps its lines and its cursor like a terminal. pyte
        does the other changes: more lines, and fewer or more columns.
        """
        new_lines = lines or self.lines
        if new_lines < self.lines:
            self._remove_lines(new_lines)
        super().resize(new_lines, columns)

    def _remove_lines(self, new_lines: int) -> None:
        # This method does all of the height change, so pyte sees no change of
        # lines. It also does the two steps of the pyte resize that a change of
        # lines needs: all lines are dirty, and the margins go back to the full
        # screen.
        removed_at_top = max(0, self.cursor.y + 1 - new_lines)
        kept_rows = tuple(
            (row - removed_at_top, line)
            for row, line in self.buffer.items()
            if removed_at_top <= row < removed_at_top + new_lines
        )
        self.buffer.clear()
        self.buffer.update(kept_rows)
        self.cursor.y -= removed_at_top
        self.lines = new_lines
        self.dirty.update(range(new_lines))
        self.set_margins()
