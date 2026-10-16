# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the native records that a control request needs.

A native key write or paste that succeeds says only that the terminal took the
input. It does not say that OpenCode2 acted on it. Every control here therefore
reads the session's own event log from the byte position it held BEFORE the
request: an old matching record cannot confirm a new request.

A control reads only the records that it needs from the log, and not the full
history. The source reads complete lines only, so a line that has no line
feed yet is not a record here. The plugin writes each record with
`JSON.stringify`, which writes most text as it is. So the line of a record
with such an identifier has the bytes of that identifier.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

from harness import file_lines
from harness.impl.opencode2.records import NativeRecord
from harness.impl.opencode2.sources import OpenCodeSource

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from harness.file_blocks import FileLine
    from harness.models.raw_events import RawEventSourceContext

READ_INTERVAL_SECONDS = 0.1
# JSON.stringify writes these characters with an escape.
ESCAPED_CHARACTERS = frozenset('"\\')
LINE_FEED = b"\n"


def last_root_record(source_reference: str) -> NativeRecord | None:
    """Read the newest record of the root session.

    Returns:
        The record, or None when the log has no record of the root session.

    """
    records = _complete_records(file_lines.last_lines(source_reference))
    return next((record for record in records if record.session.parent_id is None), None)


def last_records_with(source_reference: str, text: str) -> Iterator[NativeRecord]:
    """Read, from the newest backwards, the records whose line has a text.

    A text that `JSON.stringify` writes with an escape does not give a byte
    search, so then each record comes.

    Returns:
        The records whose line can have the text.

    """
    written_as_is = text.isprintable() and ESCAPED_CHARACTERS.isdisjoint(text)
    needle = text.encode() if written_as_is else b""
    return _complete_records(file_lines.last_lines_with(source_reference, (needle,)))


def records_with(source_reference: str, texts: tuple[str, ...]) -> Iterator[NativeRecord]:
    """Read, in log order, the records whose line has one of the texts.

    Each text must be one that `JSON.stringify` writes as it is.

    Returns:
        The records.

    """
    needles = tuple(text.encode() for text in texts)
    return _complete_records(file_lines.lines_with(source_reference, needles))


def last_position(source_reference: str) -> str | None:
    """Read the position of the newest complete line.

    A source that reads after this position gives the records that come later.

    Returns:
        The position, or None when the log has no complete line.

    """
    for line in file_lines.last_lines(source_reference):
        if line.content.endswith(LINE_FEED):
            return str(line.position)
    return None


def position(source_reference: str) -> str | None:
    """Read the log position that a control request starts from.

    Returns:
        The last read position, or None when the log is unavailable.

    """
    try:
        size = Path(source_reference).stat().st_size
    except OSError:
        return None
    return str(max(size - 1, 0))


def observed(
    raw_event_source_context: RawEventSourceContext,
    after_position: str | None,
    matches: Callable[[NativeRecord], bool],
    seconds: float,
) -> bool:
    """Wait for a new native record that confirms the request.

    Returns:
        True when a matching record arrives inside the time limit.

    """
    source = OpenCodeSource(raw_event_source_context)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        records = source.read(after_position)
        if any(matches(NativeRecord.model_validate_json(record.payload)) for record in records):
            return True
        if records:
            after_position = records[-1].source_position or after_position
        time.sleep(READ_INTERVAL_SECONDS)
    return False


def _complete_records(lines: Iterator[FileLine]) -> Iterator[NativeRecord]:
    for line in lines:
        if line.content.endswith(LINE_FEED):
            yield NativeRecord.model_validate_json(line.content)
