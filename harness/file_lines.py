# Copyright (c) 2026 Zhambyl Yermagambet
"""Find lines of an append-only native file without a Python step for each line.

A transcript, a rollout or a native log can be hundreds of MB. A reader that
needs some records reads the file in large blocks and finds the records with
a byte search, forwards from the start or backwards from a position.
`file_blocks` tells which lines count.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import TYPE_CHECKING

from harness.file_blocks import backward_blocks, forward_blocks

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator

    from harness.file_blocks import FileLine


def lines_with(
    path: str,
    needles: Collection[bytes],
    end_position: int | None = None,
) -> Iterator[FileLine]:
    """Yield, in file order, each line that has one of the byte strings.

    A byte string must not have a line feed. An empty byte string is in each
    line. The caller can change the byte strings after a line, and the change
    counts for the lines after it.

    Yields:
        The lines, until the file ends or a read fails.

    """
    with contextlib.suppress(OSError), Path(path).open("rb") as source:
        for block in forward_blocks(source, end_position):
            yield from block.lines_with(needles)


def last_lines_with(
    path: str,
    needles: Collection[bytes],
    end_position: int | None = None,
) -> Iterator[FileLine]:
    """Yield, from the end backwards, each line that has one of the byte strings.

    A byte string must not have a line feed. An empty byte string is in each
    line. The caller can change the byte strings after a line, and the change
    counts for the lines before it.

    Yields:
        The lines, until the file starts or a read fails.

    """
    with contextlib.suppress(OSError), Path(path).open("rb") as source:
        for block in backward_blocks(source, end_position):
            yield from block.last_lines_with(needles)


def last_lines(path: str, end_position: int | None = None) -> Iterator[FileLine]:
    """Yield the lines of a file from the end backwards.

    Yields:
        The lines, until the file starts or a read fails.

    """
    with contextlib.suppress(OSError), Path(path).open("rb") as source:
        for block in backward_blocks(source, end_position):
            yield from block.last_lines()
