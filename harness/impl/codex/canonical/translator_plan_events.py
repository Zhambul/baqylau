# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate a proposed Codex plan and the decision about it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from harness.impl.codex.canonical import translator_dependencies as dependencies

if TYPE_CHECKING:
    from harness.impl.codex.canonical.translator_state_models import RecordSource

# The collaboration mode of a Codex turn that still plans.
PLAN_MODE = "plan"


@dataclass(frozen=True)
class PlanOwner:
    """Identify the thread that owns an open plan."""

    session_id: dependencies.translator_type_dependencies.ids.SessionId
    actor_id: dependencies.translator_type_dependencies.ids.ActorId


def plan_owner(record_source: RecordSource) -> PlanOwner:
    """Name the thread whose next turn start resolves its proposed plan.

    Codex 0.156 continues a session in a later history page after a rewind,
    so the next turn can start in another file than the plan. The thread is
    the same, so the open plan is kept by session and actor, not by file.

    Returns:
        The session and the actor of the record.

    """
    return PlanOwner(record_source.raw_event.session_id, record_source.raw_event.actor_id)


def plan_event(
    record_source: RecordSource,
    record: dependencies.record_canonical_namespaces.record_interaction_records.PlanRecord,
) -> dependencies.translator_type_dependencies.event_base.CanonicalEvent[
    dependencies.translator_type_dependencies.event_base.EventPayload
]:
    """Build a proposed plan from its native record.

    Returns:
        The plan event with its attention identifier and content.

    """
    attention_id = plan_attention_id(record_source, record)
    content = dependencies.translator_codex_dependencies.support.content(record.text or "", markdown=True)
    payload = dependencies.translator_domain_values.event_work.PlanProposed(attention_id, content)
    return dependencies.translator_codex_dependencies.support.event(
        record_source.raw_event,
        dependencies.translator_service_dependencies.CanonicalEventDraft(
            "plan",
            str(attention_id),
            "proposed",
            payload,
            occurred_at=record_source.occurred_at,
        ),
    )


def plan_attention_id(
    record_source: RecordSource,
    record: dependencies.record_canonical_namespaces.record_interaction_records.PlanRecord,
) -> dependencies.translator_type_dependencies.ids.AttentionId:
    """Name the attention of a proposed plan.

    Returns:
        The attention identifier.

    """
    return attention_id_of_plan(
        dependencies.translator_id_dependencies.ids_conversation_types.CodexAttentionId(
            record.id or record_source.native_identity,
        ),
    )


def attention_id_of_plan(
    codex_attention_id: dependencies.translator_id_dependencies.ids_conversation_types.CodexAttentionId,
) -> dependencies.translator_type_dependencies.ids.AttentionId:
    """Name the attention of a proposed plan from its native identifier.

    Returns:
        The attention identifier.

    """
    return dependencies.translator_id_dependencies.ids_attention.attention_id_from_codex(codex_attention_id)


def plan_resolved_event(
    record_source: RecordSource,
    attention_id: dependencies.translator_type_dependencies.ids.AttentionId,
    mode: str | None,
) -> dependencies.translator_type_dependencies.event_base.CanonicalEvent[
    dependencies.translator_type_dependencies.event_base.EventPayload
]:
    """Resolve a proposed plan when the next turn starts.

    Codex starts the next turn only after the person left the plan dialog.
    A turn that is still in plan mode asks for a changed plan. A dashboard
    decision with the same state has the same event identity, so the store
    keeps one resolution.

    Returns:
        The plan resolution event.

    """
    state = dependencies.translator_domain_values.outcomes.PlanState.APPROVED
    if mode == PLAN_MODE:
        state = dependencies.translator_domain_values.outcomes.PlanState.CHANGES_REQUESTED
    payload = dependencies.translator_domain_values.event_work.PlanResolved(attention_id, state, None, edited=False)
    return dependencies.translator_codex_dependencies.support.event(
        record_source.raw_event,
        dependencies.translator_service_dependencies.CanonicalEventDraft(
            "plan",
            str(attention_id),
            dependencies.translator_service_dependencies.plan_resolution_phase(payload),
            payload,
            occurred_at=record_source.occurred_at,
        ),
    )
