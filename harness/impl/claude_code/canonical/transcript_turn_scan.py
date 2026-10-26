# Copyright (c) 2026 Zhambyl Yermagambet
"""Recover Claude prompt ancestry from transcript history."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

from harness import file_lines
from harness.impl.claude_code.canonical import records
from harness.impl.claude_code.canonical.transcript_model_commands import SlashCommandTranscriptRecord
from harness.impl.claude_code.canonical.transcript_model_core import PromptTranscriptRecord
from harness.impl.claude_code.canonical.transcript_model_notifications import AncestryLine
from harness.impl.claude_code.canonical.transcript_parser import parse_line

if TYPE_CHECKING:
    from collections.abc import Iterator

    from harness.file_blocks import FileLine


def is_task_prompt(document: records.TranscriptDocument) -> bool:
    """Check for a delivered task notification.

    A notification that goes only into the transcript calls no model, so it
    opens no turn.

    Returns:
        True if the record is a task prompt, not a queue update.

    """
    return (
        document.type == "user"
        and document.origin is not None
        and document.origin.kind == "task-notification"
        and not document.queue_transcript_only
    )


def prompt_turn_before(
    path: str,
    before_position: str,
    parent_uuid: str | None,
) -> AncestryLine | None:
    """Find the prompt ancestor of a response that has no open turn.

    The ancestor is a prompt, a task notification, or a slash command. A
    slash command opens no turn, so the first answer to it names its turn.

    The walk reads the transcript from the response backwards, and only as
    far as the ancestor. The record of an identity is its last valid record
    before the response: each line after it was read first.

    Returns:
        The prompt record that opened the turn of the response.

    """
    if parent_uuid is None:
        return None
    try:
        end_position = int(before_position)
    except ValueError:
        return None
    return _prompt_ancestor(parent_uuid, _TurnAncestry(file_lines.last_lines(path, end_position)))


class _TurnAncestry:
    """Read the ancestry lines of a transcript from the end backwards, when the walk needs them."""

    def __init__(self, lines: Iterator[FileLine]) -> None:
        """Keep the lines that the walk did not read yet."""
        self._lines = lines
        self.ancestry_lines: dict[str, AncestryLine] = {}

    def get(self, identity: str) -> AncestryLine | None:
        """Return the last valid record of one identity.

        Returns:
            The record, or None when no line before the response has the identity.

        """
        known = self.ancestry_lines.get(identity)
        if known is not None:
            return known
        for line in self._lines:
            ancestry = _ancestry_line(line.content)
            if ancestry is None or ancestry.identity in self.ancestry_lines:
                continue
            self.ancestry_lines[ancestry.identity] = ancestry
            if ancestry.identity == identity:
                return ancestry
        return None


def _ancestry_line(line: bytes) -> AncestryLine | None:
    try:
        document = records.TranscriptDocument.model_validate_json(line)
    except ValidationError:
        return None
    if document.uuid is None:
        return None
    try:
        parsed = parse_line(line.decode())
    except (UnicodeDecodeError, ValidationError):
        parsed = None
    is_prompt = (
        is_task_prompt(document)
        or (isinstance(parsed, PromptTranscriptRecord) and not parsed.meta)
        or isinstance(parsed, SlashCommandTranscriptRecord)
    )
    return AncestryLine(document.uuid, document.parent_uuid, is_prompt, document.prompt_id)


def _prompt_ancestor(parent_uuid: str, turn_ancestry: _TurnAncestry) -> AncestryLine | None:
    identity: str | None = parent_uuid
    visited: set[str] = set()
    while identity is not None and identity not in visited:
        ancestry_line = turn_ancestry.get(identity)
        if ancestry_line is None:
            return None
        if ancestry_line.is_prompt:
            return ancestry_line
        visited.add(identity)
        identity = ancestry_line.parent_identity
    return None
