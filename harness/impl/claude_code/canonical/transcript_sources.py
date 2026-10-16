# Copyright (c) 2026 Zhambyl Yermagambet
"""Parse Claude transcript records and resolve child ownership."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import ValidationError

from domain import ids as domain_ids
from harness import file_lines
from harness.impl.claude_code import ids as claude_ids
from harness.impl.claude_code.canonical import records, transcript

if TYPE_CHECKING:
    from pathlib import Path

    from harness.models import raw_events as raw_event_models

TEXT_ENCODING = "utf-8"
TRANSCRIPT_SUFFIX = ".jsonl"


@dataclass(frozen=True)
class ActorContext:
    """Contain one transcript actor identity."""

    actor_id: domain_ids.ActorId
    parent_actor_id: domain_ids.ActorId | None


def team_message_context(
    record: transcript.TeamMessageTranscriptRecord,
    context: raw_event_models.RawEventSourceContext,
    source_path: str,
) -> ActorContext:
    """Return the actor context of one team message.

    Returns:
        The actor context.

    """
    sender_text = record.sender
    keep_context = not sender_text or (
        sender_text == transcript.LEAD_TEAMMATE_ID and context.parent_actor_id is not None
    )
    if keep_context:
        return ActorContext(context.actor_id, context.parent_actor_id)
    sender = (
        context.lead_actor_id
        if sender_text == transcript.LEAD_TEAMMATE_ID
        else claude_ids.actor_id_from_claude_code(
            transcript.teammate_actor_id(source_path, sender_text) or claude_ids.ClaudeCodeActorId(sender_text),
        )
    )
    parent_actor_id = None if sender == context.lead_actor_id else context.lead_actor_id
    return ActorContext(sender, parent_actor_id)


def child_actor_id(child_path: Path) -> domain_ids.ActorId | None:
    """Return the actor ID from one child transcript path.

    Returns:
        The actor ID, if the path has one.

    """
    filename = child_path.name
    actor_name = filename[len("agent-") : -len(TRANSCRIPT_SUFFIX)]
    if not actor_name:
        return None
    return claude_ids.actor_id_from_claude_code(claude_ids.ClaudeCodeActorId(actor_name))


def tool_call_position(path: Path, call_id: claude_ids.ClaudeCodeCallId) -> int | None:
    """Return the byte position of the transcript line that makes one native tool call.

    Returns:
        The position where the line starts, or None if the transcript has no such call.

    """
    call_bytes = str(call_id).encode(TEXT_ENCODING)
    for line in file_lines.lines_with(str(path), (call_bytes,)):
        if line_has_tool_call(line.content, call_id):
            return line.position
    return None


def tool_call_before(path: str, call_id: claude_ids.ClaudeCodeCallId, end_position: int) -> bool:
    """Return whether a transcript makes one native tool call before a position.

    The search goes from the position backwards, because the call is usually
    a short time before the line that names it.

    Returns:
        True if a line before the position makes the call.

    """
    call_bytes = str(call_id).encode(TEXT_ENCODING)
    call_lines = file_lines.last_lines_with(path, (call_bytes,), end_position)
    return any(line_has_tool_call(line.content, call_id) for line in call_lines)


def line_has_tool_call(line: bytes, call_id: claude_ids.ClaudeCodeCallId) -> bool:
    """Return whether one transcript line has a native tool call.

    Returns:
        True if the line has the call.

    """
    if str(call_id).encode(TEXT_ENCODING) not in line:
        return False
    try:
        assistant = records.AssistantRecord.model_validate_json(line)
    except ValidationError:
        return False
    content = None if assistant.message is None else assistant.message.content
    return isinstance(content, list) and any(
        isinstance(block, records.ToolUseBlock) and block.id == call_id for block in content
    )
