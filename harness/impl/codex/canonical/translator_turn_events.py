# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the facts that end a completed Codex turn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.canonical import translator_dependencies as dependencies
from harness.impl.codex.canonical.translator_core_values import FINISHED_PHASE

if TYPE_CHECKING:
    from harness.impl.codex.canonical.translator_state_models import RecordSource


def turn_completed_events(
    record_source: RecordSource,
    record: dependencies.record_canonical_namespaces.record_task_records.TaskCompleteRecord,
    turn_id: dependencies.translator_type_dependencies.ids.TurnId,
) -> list[
    dependencies.translator_type_dependencies.event_base.CanonicalEvent[
        dependencies.translator_type_dependencies.event_base.EventPayload
    ]
]:
    """Build the finish of a completed turn; an error that ended the turn fails it.

    The error text goes to a system message before the finish, so the feed
    shows why the turn failed.

    Returns:
        The error message, when the error has text, and the turn finish.

    """
    events = [_error_message(record_source, record.error, turn_id)] if record.error else []
    finished = dependencies.translator_domain_events.event_conversation.TurnFinished(
        None, dependencies.translator_codex_dependencies.support.outcome_of(succeeded=record.error is None),
    )
    events.append(dependencies.translator_codex_dependencies.support.event(
        record_source.raw_event,
        dependencies.translator_service_dependencies.CanonicalEventDraft(
            "turn", str(turn_id), FINISHED_PHASE, finished, turn_id=turn_id, occurred_at=record_source.occurred_at,
        ),
    ))
    return events


def _error_message(
    record_source: RecordSource,
    error: str,
    turn_id: dependencies.translator_type_dependencies.ids.TurnId,
) -> dependencies.translator_type_dependencies.event_base.CanonicalEvent[
    dependencies.translator_type_dependencies.event_base.EventPayload
]:
    message_id = dependencies.translator_id_dependencies.ids_conversation.message_id_from_codex(
        dependencies.translator_id_dependencies.ids_conversation_types.CodexMessageId(
            f"{record_source.native_identity}:error",
        ),
    )
    message = dependencies.translator_domain_events.event_conversation.MessageCreated(
        message_id,
        dependencies.translator_domain_values.messaging.MessageRole.SYSTEM,
        dependencies.translator_codex_dependencies.support.content(error),
        dependencies.translator_domain_values.messaging.MessagePhase.SYNTHETIC,
        None,
    )
    return dependencies.translator_codex_dependencies.support.event(
        record_source.raw_event,
        dependencies.translator_service_dependencies.CanonicalEventDraft(
            "message", str(message_id), "created", message, turn_id=turn_id, occurred_at=record_source.occurred_at,
        ),
    )
