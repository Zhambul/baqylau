# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the same lines with a block byte search as a loop of `readline()` from the start."""

from __future__ import annotations

from itertools import product
from typing import TYPE_CHECKING

from harness import file_blocks, file_lines

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    import pytest

# An empty line, a line longer than a block, and a last line with no line feed.
SAMPLE_FILES = (
    b"",
    b"a\n",
    b"ab\nxy\n\nbab",
    b"\n\nab\n",
    b"xyxyxyxyxyab\nab\nzz",
    b"bxa\naxb\nxy\n",
)
BLOCK_SIZES = (1, 2, 3, 64)
type PlacedLine = tuple[int, bytes]
NEEDLES = (b"a", b"ab", b"xy", b"b", b"", b"zz")


def _readline_lines(path: Path, end_position: int | None) -> list[PlacedLine]:
    """Read the lines that start before the end position, as the old scans did.

    Returns:
        Each line with the position where it starts.

    """
    lines: list[PlacedLine] = []
    with path.open("rb") as source:
        while end_position is None or source.tell() < end_position:
            position = source.tell()
            line = source.readline()
            if not line:
                break
            lines.append((position, line))
    return lines


def _pairs(lines: Iterator[file_blocks.FileLine]) -> list[PlacedLine]:
    return [(line.position, line.content) for line in lines]


def _end_positions(content: bytes) -> tuple[int | None, ...]:
    positions = range(len(content) + 3)
    return (None, -1, *positions)


def _with_needles(lines: list[PlacedLine], *needles: bytes) -> list[PlacedLine]:
    kept: list[PlacedLine] = []
    for position, line in lines:
        if any(needle in line for needle in needles):
            kept.append((position, line))
    return kept


def _assert_same_lines(path: Path, end_position: int | None, needle: bytes) -> None:
    expected = _readline_lines(path, end_position)
    name = str(path)
    found = _pairs(file_lines.lines_with(name, (needle, b"zz"), end_position))
    found_backwards = _pairs(file_lines.last_lines_with(name, (needle,), end_position))
    assert found == _with_needles(expected, needle, b"zz")
    assert _pairs(file_lines.last_lines(name, end_position)) == list(reversed(expected))
    assert found_backwards == list(reversed(_with_needles(expected, needle)))


def test_block_search_gives_readline_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the same lines in each direction, also for a line longer than a block.

    The end position can be in a line, after the file, or not there. The last
    line can have no line feed.
    """
    path = tmp_path / "native.jsonl"
    for content, block_size in product(SAMPLE_FILES, BLOCK_SIZES):
        path.write_bytes(content)
        monkeypatch.setattr(file_blocks, "BLOCK_BYTES", block_size)
        for end_position, needle in product(_end_positions(content), NEEDLES):
            _assert_same_lines(path, end_position, needle)


def test_a_missing_file_has_no_lines(tmp_path: Path) -> None:
    """Give no lines when the file cannot be read."""
    path = str(tmp_path / "missing.jsonl")

    assert not list(file_lines.lines_with(path, (b"a",)))
    assert not list(file_lines.last_lines_with(path, (b"a",)))
    assert not list(file_lines.last_lines(path))
