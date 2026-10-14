# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the part of a fork transcript that is a copy of its parent's history."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

from harness import file_tail
from harness.impl.claude_code.canonical import transcript
from harness.impl.claude_code.ids import ClaudeCodeCallId

if TYPE_CHECKING:
    from harness.impl.claude_code.canonical import records

TEXT_ENCODING = "utf-8"
SCAN_BATCH_SIZE = 500


def spawn_call_id(meta: records.AgentMetaFile) -> ClaudeCodeCallId | None:
    """Return the call that spawned a fork.

    Returns:
        The call identifier, or None for a child that is not a fork.

    """
    if meta.is_fork and meta.tool_use_id:
        return ClaudeCodeCallId(meta.tool_use_id)
    return None


class ForkHistory:
    """Tell which lines of a fork transcript are a copy of its parent's history.

    Claude Code starts a fork transcript with a copy of the parent's
    conversation. The parent's facts already came from the parent's own
    sources, so the copy is not work of the fork. The first record that the
    fork writes itself carries the result of the call that spawned it.
    """

    def __init__(self, path: str, spawn_call_id: ClaudeCodeCallId) -> None:
        """Initialize the history of one fork transcript."""
        self._tail = file_tail.CompleteLineTail(path)
        self._spawn_call_id = spawn_call_id
        self._scanned: str | None = None
        self._body_position: int | None = None

    def copied(self, position: int) -> bool:
        """Tell whether the line at a byte position is a copy of the parent's history.

        Until the fork writes its first record, each line is a copy.

        Returns:
            True for a line of the copy.

        """
        if self._body_position is None:
            self._scan()
        return self._body_position is None or position < self._body_position

    def _scan(self) -> None:
        # Each scan reads only the lines after the last scan.
        while lines := self._tail.read(self._scanned, SCAN_BATCH_SIZE):
            for line in lines:
                if _spawn_result(line.content, self._spawn_call_id):
                    self._body_position = line.position
                    return
            self._scanned = str(lines[-1].position)


def _spawn_result(content: bytes, spawn_call_id: ClaudeCodeCallId) -> bool:
    if spawn_call_id.encode(TEXT_ENCODING) not in content:
        return False
    try:
        record = transcript.parse_line(content.decode(TEXT_ENCODING))
    except (UnicodeDecodeError, ValidationError):
        return False
    return isinstance(record, transcript.ResultsTranscriptRecord) and any(
        block.tool_use_id == spawn_call_id for block in record.blocks
    )
