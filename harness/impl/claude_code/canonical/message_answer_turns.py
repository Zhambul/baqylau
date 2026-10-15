# Copyright (c) 2026 Zhambyl Yermagambet
"""Open the turn of a Claude Code answer that no prompt opened."""

from domain import event_base, event_conversation
from domain.ids import TurnId
from harness.impl.claude_code import ids
from harness.impl.claude_code.canonical import message_models, message_subject_values, prompt_turns, support, transcript
from harness.impl.claude_code.canonical.turns import TurnSemantics
from harness.models import raw_event_builders


def reply_identity(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
) -> ids.ClaudeCodeMessageId:
    """Name the reply of an assistant record. All records of one reply have the reply id.

    Returns:
        The reply identifier.

    """
    message_id = None if response.message is None else response.message.id
    return ids.ClaudeCodeMessageId(str(message_id or source.native_identity))


def answer_turn_events(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
    turn_semantics: TurnSemantics,
) -> list[event_base.CanonicalEvent[event_base.EventPayload]]:
    """Open a turn for an answer that no prompt opened.

    Claude Code also answers input that opens no turn here: a slash command, a
    monitor event, a teammate or peer message, or the notification of a
    subagent. The first
    record of such an answer opens its turn. The turn has the name that its
    prompt gives when no turn of the actor used that name, and else the name
    of the record. The synthetic "No response requested." reply ends no turn,
    so it opens none.

    Returns:
        The turn start event, or no events when the answer has a turn.

    """
    raw_event = source.raw_event
    if response.model.model_name == support.SYNTHETIC_MODEL_ID and not response.failed:
        return []
    if not turn_semantics.waits_for_answer(raw_event, reply_identity(source, response)):
        return []
    turn_id = turn_semantics.unused_turn(raw_event, _prompt_turn(source), source.native_identity)
    turn_semantics.begin(raw_event, turn_id)
    draft = raw_event_builders.CanonicalEventDraft(
        message_subject_values.TURN_SUBJECT,
        str(turn_id),
        message_subject_values.STARTED_PHASE,
        event_conversation.TurnStarted(None),
        turn_id=turn_id,
        occurred_at=source.occurred_at,
    )
    return [support.event(raw_event, draft)]


def _prompt_turn(source: message_models.TranscriptSource) -> TurnId | None:
    raw_event = source.raw_event
    prompt = transcript.prompt_turn_before(
        raw_event.source_name, raw_event.source_position, source.document.parent_uuid,
    )
    if prompt is None:
        return None
    if prompt.prompt_id is None:
        return ids.turn_id_from_claude_code(ids.ClaudeCodeTurnId(prompt.identity))
    return prompt_turns.prompt_turn_id(raw_event, prompt.prompt_id)
