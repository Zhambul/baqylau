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
from operator import attrgetter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator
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
    """Whole lines of a file and the byte position where the first line starts."""

    position: int
    content: bytes

    @property
    def end(self) -> int:
        """The byte position after the last line."""
        return self.position + len(self.content)

    def lines_with(self, needles: tuple[bytes, ...]) -> Iterator[FileLine]:
        """Yield, in file order, each line that has one of the byte strings.

        Yields:
            The lines of this block.

        """
        found = {line for needle in needles for line in self._needle_lines(needle)}
        yield from sorted(found, key=attrgetter("position"))

    def last_lines_with(self, needle: bytes) -> Iterator[FileLine]:
        """Yield, from the end backwards, each line that has a byte string that is not empty.

        Yields:
            The lines of this block.

        """
        hit = self.content.rfind(needle)
        while hit >= 0:
            line = self._line_at(hit)
            yield line
            line_start = line.position - self.position
            if not line_start:
                return
            hit = self.content.rfind(needle, 0, line_start - 1)

    def last_lines(self) -> Iterator[FileLine]:
        """Yield the lines from the end backwards.

        Yields:
            The lines of this block.

        """
        line_end = len(self.content)
        while line_end > 0:
            line = self._line_at(line_end - 1)
            yield line
            line_end = line.position - self.position

    def split(self, index: int) -> tuple[LineBlock, LineBlock]:
        """Split the block at an index.

        Returns:
            The bytes before the index and the bytes from the index, each with its position.

        """
        return (
            LineBlock(self.position, self.content[:index]),
            LineBlock(self.position + index, self.content[index:]),
        )

    def _line_at(self, hit: int) -> FileLine:
        line_start = self.content.rfind(LINE_FEED, 0, hit) + 1
        line_end = self.content.find(LINE_FEED, hit) + 1
        if not line_end:
            line_end = len(self.content)
        return FileLine(self.position + line_start, self.content[line_start:line_end])

    def _needle_lines(self, needle: bytes) -> Iterator[FileLine]:
        hit = self.content.find(needle)
        while 0 <= hit < len(self.content):
            line = self._line_at(hit)
            yield line
            hit = self.content.find(needle, line.end - self.position)


def forward_blocks(source: BinaryIO, end_position: int | None) -> Iterator[LineBlock]:
    """Read the lines before an end position in blocks, from the start.

    Yields:
        The blocks in file order, until the file ends.

    """
    region_end = _region_end(source, end_position)
    source.seek(0)
    partial_line_block = LineBlock(0, b"")
    while partial_line_block.end < region_end:
        chunk = source.read(min(BLOCK_BYTES, region_end - partial_line_block.end))
        if not chunk:
            return
        block, partial_line_block = _forward_split(partial_line_block, chunk, region_end)
        yield block


def backward_blocks(source: BinaryIO, end_position: int | None) -> Iterator[LineBlock]:
    """Read the lines before an end position in blocks, from the end.

    Yields:
        The blocks from the end backwards, until the file starts.

    """
    partial_line_block = LineBlock(_region_end(source, end_position), b"")
    while partial_line_block.position > 0:
        start = max(0, partial_line_block.position - BLOCK_BYTES)
        source.seek(start)
        size = partial_line_block.position - start
        chunk = source.read(size)
        if len(chunk) != size:
            return
        block, partial_line_block = _backward_split(start, chunk + partial_line_block.content)
        yield block


def _forward_split(
    partial_line_block: LineBlock, chunk: bytes, region_end: int,
) -> tuple[LineBlock, LineBlock]:
    """Split the read bytes at the last line feed.

    Returns:
        The whole lines, and the start of a line that the next read ends.

    """
    lines = LineBlock(partial_line_block.position, partial_line_block.content + chunk)
    if lines.end == region_end:
        return lines, LineBlock(region_end, b"")
    return lines.split(lines.content.rfind(LINE_FEED) + 1)


def _backward_split(start: int, content: bytes) -> tuple[LineBlock, LineBlock]:
    """Split the read bytes after the first line feed.

    Returns:
        The whole lines, and the end of a line that starts before the read.

    """
    # Before the first line feed is the end of a line that starts before the read.
    first_feed = content.find(LINE_FEED)
    line_end_size = first_feed + 1 or len(content) if start else 0
    line_end, lines = LineBlock(start, content).split(line_end_size)
    return lines, line_end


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
