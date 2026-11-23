# Copyright (c) 2026 Zhambyl Yermagambet
"""Dispatch Claude Code transcript translation."""

from dataclasses import replace

from domain import event_base, event_conversation
from harness.impl.claude_code.canonical import message_models, records, transcript
from harness.impl.claude_code.canonical.message_collaboration_dispatch import translate_collaboration_record
from harness.impl.claude_code.canonical.message_commands import prompt_turn
from harness.impl.claude_code.canonical.message_conversation_dispatch import translate_conversation_record
from harness.impl.claude_code.canonical.message_direct_dispatch import translate_direct_record
from harness.impl.claude_code.canonical.message_source import transcript_source
from harness.impl.claude_code.canonical.transcript_event_source import LEAD_TRANSCRIPT_SOURCE
from harness.impl.claude_code.canonical.transcript_turn_scan import is_task_prompt
from harness.models import raw_events


def translate_transcript(
    raw_event: raw_events.RawEvent,
    transcript_document: records.TranscriptDocument,
    record: transcript.TranscriptRecord,
    semantics: message_models.TranscriptSemantics,
) -> list[event_base.CanonicalEvent[event_base.EventPayload]]:
    """Translate a transcript record.

    Returns:
        The canonical events.

    """
    source = transcript_source(raw_event, transcript_document)
    turn_events = (
        [
            replace(started, payload=event_conversation.TurnStarted(None))
            for started in prompt_turn(source, semantics.turns)
        ]
        if is_task_prompt(transcript_document) and _answered_by_its_actor(raw_event)
        else []
    )
    translated = translate_direct_record(source, record, semantics)
    if translated is not None:
        return [*turn_events, *translated]
    translated = translate_collaboration_record(source, record, semantics)
    if translated is not None:
        return [*turn_events, *translated]
    return [*turn_events, *translate_conversation_record(source, record, semantics)]


def _answered_by_its_actor(raw_event: raw_events.RawEvent) -> bool:
    """Tell whether the actor of a transcript line answers it.

    The source gives some lines of the lead transcript to another actor, for
    example the notification of a finished subagent to that subagent, for the
    fact that ends its assignment. The prompt hook of the notification opens
    the turn of the lead (`hook_prompts`). Without that hook, the first answer
    of the lead opens it.

    Returns:
        False for a lead transcript line that the source gave to another actor.

    """
    return raw_event.source_type != LEAD_TRANSCRIPT_SOURCE or raw_event.parent_actor_id is None
