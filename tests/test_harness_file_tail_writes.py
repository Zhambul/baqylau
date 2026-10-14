# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a line that the harness writes while the tail reads its file."""

from __future__ import annotations

import os
from functools import partialmethod
from pathlib import Path
from typing import IO, TYPE_CHECKING, Self

import pytest

from harness.file_tail import CompleteLineTail

if TYPE_CHECKING:
    from collections.abc import Callable

FIRST_LINE = b'{"type":"first"}\n'
SECOND_LINE = b'{"type":"second"}\n'
FIRST_AND_PART_OF_SECOND = b'{"type":"first"}\n{"type":'
LINE_LIMIT = 100


class _WriteAtEndOfFile:
    """Append a line when the reader first reaches the end of the file."""

    def __init__(self, source: IO[bytes], path: Path, line: bytes) -> None:
        self._source = source
        self._path = path
        self._line = line

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exception: object) -> None:
        self._source.close()

    def __getattr__(self, name: str) -> object:
        return getattr(self._source, name)

    def readline(self) -> bytes:
        content = self._source.readline()
        if not content.endswith(b"\n") and self._line:
            descriptor = os.open(self._path, os.O_WRONLY | os.O_APPEND)
            os.write(descriptor, self._line)
            os.close(descriptor)
            self._line = b""
        return content


def _open_with_writer(
    file_path: Path,
    native_open: Callable[..., IO[bytes]],
    line: bytes,
    *_arguments: object,
    **_options: object,
) -> _WriteAtEndOfFile:
    return _WriteAtEndOfFile(native_open(file_path, "rb"), file_path, line)


@pytest.mark.parametrize(
    ("first_content", "written"),
    [(FIRST_LINE, SECOND_LINE), (FIRST_AND_PART_OF_SECOND, b'"second"}\n')],
    ids=["new line", "completed line"],
)
def test_line_written_during_a_read_is_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    first_content: bytes,
    written: bytes,
) -> None:
    """Read a line that the harness writes while the tail reads the end of the file.

    The kernel notice for that write wakes the engine, and the next read must
    not take the file as unchanged.
    """
    path = tmp_path / "events.jsonl"
    path.write_bytes(first_content)
    tail = CompleteLineTail(str(path))
    position = str(tail.read(None, LINE_LIMIT)[0].position)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", partialmethod(_open_with_writer, Path.open, written))
        assert tail.read(position, LINE_LIMIT) == ()

    assert [line.content for line in tail.read(position, LINE_LIMIT)] == [SECOND_LINE]
