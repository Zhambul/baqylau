# Copyright (c) 2026 Zhambyl Yermagambet
"""Search a file for byte strings that the caller changes during the search."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness import file_blocks, file_lines

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    import pytest

# A line longer than the smallest block, and lines that start at each block edge.
LINES = (b"a1\n", b"b2\n", b"a3 long line\n", b"b4\n")
BLOCK_SIZES = (1, 2, 3, 5, 64)


def _found_lines(lines: Iterator[file_blocks.FileLine], needles: set[bytes], added: bytes) -> list[bytes]:
    found: list[bytes] = []
    for line in lines:
        found.append(line.content)
        needles.add(added)
    return found


def _native_file(tmp_path: Path) -> str:
    path = tmp_path / "native.jsonl"
    path.write_bytes(b"".join(LINES))
    return str(path)


def test_new_byte_string_counts_for_later_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a byte string that the caller adds after a line only for the lines after it."""
    path = _native_file(tmp_path)
    for block_size in BLOCK_SIZES:
        monkeypatch.setattr(file_blocks, "BLOCK_BYTES", block_size)
        needles = {b"a3"}
        found = _found_lines(file_lines.lines_with(path, needles), needles, b"b")
        assert found == list(LINES[2:])


def test_new_byte_string_counts_for_earlier_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a byte string that the caller adds after a line only for the lines before it, from the end."""
    path = _native_file(tmp_path)
    for block_size in BLOCK_SIZES:
        monkeypatch.setattr(file_blocks, "BLOCK_BYTES", block_size)
        needles = {b"b2", b"zz"}
        found = _found_lines(file_lines.last_lines_with(path, needles), needles, b"a1")
        assert found == [LINES[1], LINES[0]]
