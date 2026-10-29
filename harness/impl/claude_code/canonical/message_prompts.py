# Copyright (c) 2026 Zhambyl Yermagambet
"""Dispatch Claude Code prompt translation, and the queued prompts that go back to the input."""

from domain import content, event_base, event_conversation, messaging
from harness.impl.claude_code.canonical import (
    message_models,
    message_prompt_building as building,
    message_prompt_outcomes as outcomes,
    support,
    transcript,
)
from harness.models import raw_event_builders


def translate_prompt(
    source: message_models.TranscriptSource,
    record: transcript.PromptTranscriptRecord,
    semantics: message_models.TranscriptSemantics,
) -> list[event_base.CanonicalEvent[event_base.EventPayload]]:
    """Translate a prompt record.

    Returns:
        The prompt events.

    """
    skill_event = building.prompt_skill_event(source.raw_event, record, semantics.tool_calls)
    if skill_event is not None:
        return [skill_event]
    prompt_message = building.prompt_message(source, record, semantics.turns)
    if record.interrupted:
        return outcomes.interrupted_prompt_events(source, prompt_message)
    if record.resumed:
        return outcomes.resumed_prompt_events(source, prompt_message, semantics.turns)
    if prompt_message.role != messaging.MessageRole.USER or record.local:
        return [prompt_message.created]
    prompt_events = outcomes.delivered_prompt_events if record.delivered else outcomes.user_prompt_events
    return prompt_events(source, prompt_message, semantics.turns)


def queue_returned_event(
    source: message_models.TranscriptSource,
    record: transcript.QueueReturnedTranscriptRecord,
) -> event_base.CanonicalEvent[event_base.EventPayload]:
    """Translate the queued prompts that went back to the input.

    Returns:
        The canonical event that empties the queue.

    """
    draft = raw_event_builders.CanonicalEventDraft(
        "message_queue",
        source.native_identity,
        "returned",
        event_conversation.MessagesUnqueued(content.TextContent(record.text)),
        occurred_at=source.occurred_at,
    )
    return support.event(source.raw_event, draft)
