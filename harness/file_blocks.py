# Copyright (c) 2026 Zhambyl Yermagambet
"""Split an open file into large blocks of whole lines.

A line ends after its line feed. The last line of the file can have no line
feed. A line counts when it starts before the end position. With no end
position, all lines count. These are the lines that a loop of `readline()`
from the start gives.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator
    from typing import BinaryIO

BLOCK_BYTES = 1_048_576
LINE_FEED = b"\n"


@dataclass(frozen=True)
class FileLine:
    """One line of a file, with its line feed, and the byte position where it starts."""

    position: int
    content: bytes

    @property
    def end(self) -> int:
        """The byte position after the line."""
        return self.position + len(self.content)


@dataclass(frozen=True)
class LineBlock:
    """Whole lines of a file in the bytes of one read.

    The lines are `content[start:stop]`. The other bytes of the read are parts
    of lines that the next read gives whole. A search uses the indexes, so the
    lines are not copied out of the read.
    """

    offset: int
    content: bytes
    start: int
    stop: int

    def lines_with(self, needles: Collection[bytes]) -> Iterator[FileLine]:
        """Yield, in file order, each line that has one of the byte strings.

        A byte string has no line feed. The caller can change the byte strings
        after a line. The change counts for the lines after that line.

        Yields:
            The lines of this block.

        """
        next_hits: dict[bytes, int] = {}
        line_start = self.start
        while True:
            hits = (self._next_hit(needle, line_start, next_hits) for needle in needles)
            hit = min(hits, default=self.stop)
            if hit >= self.stop:
                return
            line = self._line_at(hit)
            yield line
            line_start = line.end - self.offset

    def last_lines_with(self, needles: Collection[bytes]) -> Iterator[FileLine]:
        """Yield, from the end backwards, each line that has one of the byte strings.

        A byte string has no line feed. The caller can change the byte strings
        after a line. The change counts for the lines before that line.

        Yields:
            The lines of this block.

        """
        if self.start == self.stop:
            return
        last_hits: dict[bytes, int] = {}
        # A byte string has no line feed, so the search can stop before the
        # line feed at the end of a line.
        search_end = self.stop - self.content.endswith(LINE_FEED, self.start, self.stop)
        while search_end >= self.start:
            hits = (self._last_hit(needle, search_end, last_hits) for needle in needles)
            hit = max(hits, default=-1)
            if hit < self.start:
                return
            line = self._line_at(hit)
            yield line
            search_end = line.position - self.offset - 1

    def last_lines(self) -> Iterator[FileLine]:
        """Yield the lines from the end backwards.

        Yields:
            The lines of this block.

        """
        line_end = self.stop
        while line_end > self.start:
            line = self._line_at(line_end - 1)
            yield line
            line_end = line.position - self.offset

    def _line_at(self, hit: int) -> FileLine:
        feed_before = self.content.rfind(LINE_FEED, self.start, hit)
        line_start = max(feed_before + 1, self.start)
        feed_after = self.content.find(LINE_FEED, hit, self.stop)
        line_end = self.stop if feed_after < 0 else feed_after + 1
        return FileLine(self.offset + line_start, self.content[line_start:line_end])

    def _next_hit(self, needle: bytes, line_start: int, next_hits: dict[bytes, int]) -> int:
        """Find the first index at or after a line start where a byte string is.

        The line start only goes up, so a found index at or after it stays
        correct and the search does not occur again.

        Returns:
            The index, or the stop index when the byte string is not there.

        """
        hit = next_hits.get(needle, -1)
        if hit < line_start:
            hit = self.content.find(needle, line_start, self.stop)
            if hit < 0:
                hit = self.stop
            next_hits[needle] = hit
        return hit

    def _last_hit(self, needle: bytes, search_end: int, last_hits: dict[bytes, int]) -> int:
        """Find the last index where a byte string is before an end.

        The end only goes down, so a found byte string before the end stays
        correct and the search does not occur again.

        Returns:
            The index, or -1 when the byte string is not there.

        """
        hit = last_hits.get(needle)
        if hit is None or hit + len(needle) > search_end:
            hit = self.content.rfind(needle, self.start, search_end)
            last_hits[needle] = hit
        return hit


def forward_blocks(source: BinaryIO, end_position: int | None) -> Iterator[LineBlock]:
    """Read the lines before an end position in blocks, from the start.

    Yields:
        The blocks in file order, until the file ends.

    """
    region_end = _region_end(source, end_position)
    position = 0
    while position < region_end:
        block = _block_from(source, position, region_end)
        if block is None:
            return
        yield block
        position += block.stop


def backward_blocks(source: BinaryIO, end_position: int | None) -> Iterator[LineBlock]:
    """Read the lines before an end position in blocks, from the end.

    Yields:
        The blocks from the end backwards, until the file starts.

    """
    block_end = _region_end(source, end_position)
    while block_end > 0:
        block = _block_before(source, block_end)
        if block is None:
            return
        yield block
        block_end = block.offset + block.start


def _block_from(source: BinaryIO, position: int, region_end: int) -> LineBlock | None:
    """Read the whole lines from a position. A line longer than a block comes in a larger read.

    Returns:
        The block, or None when the file became shorter during the read.

    """
    size = BLOCK_BYTES
    while True:
        wanted = min(size, region_end - position)
        source.seek(position)
        content = source.read(wanted)
        at_region_end = position + len(content) == region_end
        stop = len(content) if at_region_end else content.rfind(LINE_FEED) + 1
        if stop:
            return LineBlock(position, content, 0, stop)
        if len(content) < wanted:
            return None
        size *= 2


def _block_before(source: BinaryIO, block_end: int) -> LineBlock | None:
    """Read the whole lines before a position. A line longer than a block comes in a larger read.

    Before the first line feed of a read is the end of a line that can start
    before the read, and the next read gives that line whole.

    Returns:
        The block, or None when the file became shorter during the read.

    """
    size = BLOCK_BYTES
    while True:
        offset = max(0, block_end - size)
        source.seek(offset)
        content = source.read(block_end - offset)
        if len(content) != block_end - offset:
            return None
        start = content.find(LINE_FEED) + 1 if offset else 0
        # A read with no line feed before its last byte has no whole line.
        if not offset or 0 < start < len(content):
            return LineBlock(offset, content, start, len(content))
        size *= 2


def _region_end(source: BinaryIO, end_position: int | None) -> int:
    """Find where the last line that starts before the end position ends.

    Returns:
        The byte position after that line.

    """
    size = os.fstat(source.fileno()).st_size
    if end_position is None or end_position > size:
        return size
    if end_position <= 0:
        return 0
    source.seek(end_position - 1)
    return end_position - 1 + len(source.readline())
