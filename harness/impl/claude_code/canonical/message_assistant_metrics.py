# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate Claude Code assistant model, usage, and turn metrics."""

from dataclasses import replace

from harness.impl.claude_code.canonical import (
    message_assistant_dependencies as dependencies,
    message_models,
    message_subject_values,
    records,
)
from harness.impl.claude_code.canonical.message_answer_turns import reply_identity
from harness.models import selections


def assistant_model_events(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
    selection_semantics: selections.SelectionSemantics,
) -> list[dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]]:
    """Report a changed model selection from the assistant response.

    Returns:
        The model event, or no events if the model is absent or unchanged.

    """
    if response.model.reference is None:
        return []
    reported = selection_semantics.model(
        source.raw_event.session_id,
        source.raw_event.actor_id,
        response.model.reference,
        dependencies.work_state.ModelChangeReason.REPORTED_BY_HARNESS,
        dependencies.model_names.selection_key(response.model.model_name or ""),
    )
    if reported is None:
        return []
    draft = dependencies.raw_event_builders.CanonicalEventDraft(
        message_subject_values.MODEL_SUBJECT,
        source.native_identity,
        "reported",
        reported,
        occurred_at=source.occurred_at,
    )
    return [dependencies.support.event(source.raw_event, draft)]


def assistant_usage_events(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
) -> list[dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]]:
    """Report context size and token usage from the assistant response.

    Claude Code writes one record for each content block of a reply, and each
    record repeats the usage of the whole reply. The input and cache counts are
    final in the first record. The output count is final only in the record
    that has a stop reason, and a reply that the user interrupts has no such
    record. So a reply has two usage facts, each named by the reply: the input
    and cache counts from its first record, and the output count from its last
    record. The store keeps the first fact of each name.

    Returns:
        Context and usage events, or no events without usage and model data.

    """
    usage_record = response.message.usage if response.message else None
    if usage_record is None or response.message is None or response.model.reference is None:
        return []
    tokens = _tokens(usage_record)
    reply_identity = str(response.message.id or source.native_identity)
    events = [
        _context_event(source, response, usage_record),
        _usage_event(source, reply_identity, response.model.reference, replace(tokens, output_tokens=0)),
    ]
    if response.message.stop_reason is not None:
        output_tokens = dependencies.usage.TokenUsage(output_tokens=tokens.output_tokens)
        events.append(_usage_event(source, f"{reply_identity}:output", response.model.reference, output_tokens))
        events.extend(_advisor_usage_events(source, reply_identity, usage_record))
    return events


def _context_event(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
    usage_record: records.MessageUsage,
) -> dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]:
    context_draft = dependencies.raw_event_builders.CanonicalEventDraft(
        "context",
        source.native_identity,
        "reported",
        dependencies.event_telemetry.ContextReported(
            dependencies.model.context_used(usage_record),
            dependencies.model.context_window(response.model.model_name),
            response.model.reference,
        ),
        occurred_at=source.occurred_at,
    )
    return dependencies.support.event(source.raw_event, context_draft)


def _advisor_usage_events(
    source: message_models.TranscriptSource,
    reply_identity: str,
    usage_record: records.MessageUsage,
) -> list[dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]]:
    """Report the tokens of each advisor call in a reply.

    The usage of a reply lists an advisor call as a separate iteration, with the
    advisor model. The totals of the reply do not include it.

    Returns:
        One usage event for each advisor iteration.

    """
    return [
        _usage_event(
            source,
            f"{reply_identity}:{index}",
            dependencies.support.model_reference(dependencies.model_names.record_model(iteration.model))
            if iteration.model
            else None,
            _tokens(iteration),
        )
        for index, iteration in enumerate(usage_record.iterations or ())
        if iteration.type == records.UsageIterationType.ADVISOR_MESSAGE
    ]


def _usage_event(
    source: message_models.TranscriptSource,
    usage_identity: str,
    model_reference: dependencies.references.ModelReference | None,
    tokens: dependencies.usage.TokenUsage,
) -> dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]:
    usage_draft = dependencies.raw_event_builders.CanonicalEventDraft(
        "usage",
        usage_identity,
        "reported",
        dependencies.event_telemetry.UsageReported(
            scope=dependencies.usage.UsageScope.SESSION,
            subject_id=str(source.raw_event.session_id),
            model=model_reference,
            account=None,
            tokens=tokens,
            cumulative=False,
            cost_in_usd=None,
        ),
        occurred_at=source.occurred_at,
    )
    return dependencies.support.event(source.raw_event, usage_draft)


def _tokens(counts: records.MessageUsage | records.UsageIteration) -> dependencies.usage.TokenUsage:
    cache_creation = counts.cache_creation
    if cache_creation is None:
        cache_writes = (int(counts.cache_creation_input_tokens or 0), 0)
    else:
        cache_writes = (
            int(cache_creation.ephemeral_five_minute_input_tokens),
            int(cache_creation.ephemeral_one_hour_input_tokens),
        )
    return dependencies.usage.TokenUsage(
        input_tokens=int(counts.input_tokens or 0),
        output_tokens=int(counts.output_tokens or 0),
        cache_read_tokens=int(counts.cache_read_input_tokens or 0),
        cache_write_tokens=cache_writes[0],
        one_hour_cache_write_tokens=cache_writes[1],
    )


def assistant_turn_events(
    source: message_models.TranscriptSource,
    response: message_models.AssistantResponse,
    semantics: message_models.TranscriptSemantics,
) -> list[dependencies.event_base.CanonicalEvent[dependencies.event_base.EventPayload]]:
    """Finish a turn when its final assistant response arrives.

    Returns:
        The turn-finished event, or no events if no turn can be finished.

    """
    if not response.ends_turn:
        return []
    turn_id = semantics.turns.finished_by_transcript(source.raw_event, reply_identity(source, response))
    if turn_id is None:
        return []
    final_message_id = (
        dependencies.ids.message_id_from_claude_code(
            dependencies.ids.ClaudeCodeMessageId(f"{source.native_identity}:{response.last_text_index}"),
        )
        if response.last_text_index >= 0
        else None
    )
    draft = dependencies.raw_event_builders.CanonicalEventDraft(
        message_subject_values.TURN_SUBJECT,
        str(turn_id),
        "finished",
        dependencies.event_conversation.TurnFinished(
            final_message_id,
            dependencies.outcomes.Outcome.FAILED if response.failed else dependencies.outcomes.Outcome.SUCCEEDED,
        ),
        turn_id=turn_id,
        occurred_at=source.occurred_at,
    )
    return [dependencies.support.event(source.raw_event, draft)]
