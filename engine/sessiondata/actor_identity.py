# Copyright (c) 2026 Zhambyl Yermagambet
"""Actor identity."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from domain import (
    actor_state,
    event_actor,
    event_session,
    lifecycle,
    messaging,
)
from engine.sessiondata import actor_end, contract, naming

if TYPE_CHECKING:
    from domain import event_base, ids

CHILD = messaging.ActorRole.CHILD
TEAMMATE = messaging.ActorRole.TEAMMATE


class ActorWriter(contract.SessionDataWriter):
    """Who the actors are: their birth, their names, and whether they are done."""

    def __init__(self, model_naming: naming.ModelNaming | None = None) -> None:
        """Initialize the object."""
        self.model_naming = model_naming or naming.ModelNaming()

    def write(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        aggregate_state: contract.AggregateState,
    ) -> contract.AggregateState:
        """Write actor identity and lifecycle facts.

        Returns:
            The aggregate state.

        """
        event = canonical_event
        payload = event.payload
        if isinstance(payload, event_session.SessionFinished):
            return _finish_all_actors(aggregate_state, canonical_event.happened_at)
        if isinstance(payload, event_actor.ActorStarted):
            return _start_actor(aggregate_state, event, payload)
        actor = aggregate_state.actor(event.actor_id)
        if actor is None:
            return aggregate_state
        return self._update_actor_state(aggregate_state, actor, event, payload)

    def _update_actor_state(
        self,
        aggregate_state: contract.AggregateState,
        actor: actor_state.ActorFacts,
        event: event_base.CanonicalEvent[event_base.EventPayload],
        payload: event_base.EventPayload,
    ) -> contract.AggregateState:
        changed_actor = _actor_identity_change(actor, event, payload)
        if changed_actor is not None:
            return aggregate_state.with_actor(changed_actor)
        if isinstance(payload, event_session.ModelChanged):
            return self._change_model(aggregate_state, actor, event, payload)
        if isinstance(payload, event_session.EffortChanged):
            effort = None if payload.current == event_session.NO_EFFORT else payload.current
            state = aggregate_state.with_actor(replace(actor, effort=effort))
        else:
            state = aggregate_state
        return state

    def _change_model(
        self,
        aggregate_state: contract.AggregateState,
        actor: actor_state.ActorFacts,
        event: event_base.CanonicalEvent[event_base.EventPayload],
        payload: event_session.ModelChanged,
    ) -> contract.AggregateState:
        if payload.current.name == "<synthetic>":
            return aggregate_state  # a machine-injected record, not a model

        # The display settles HERE, through the harness's one namer, so an
        # unrefined alias ("sonnet") and its later native id show the same
        # name — and a rebuild re-settles history too.
        named_model = self.model_naming.named(event.harness, payload.current)
        return aggregate_state.with_actor(replace(actor, model=named_model))


def ends_actor(payload: event_base.EventPayload, role: messaging.ActorRole) -> bool:
    """Return whether a fact ends its actor.

    A child or teammate also ends with its assignment. The lead ends only with
    its own finish, because its assignments are the work it gives out. An
    assignment finish that the actor which gave the work reports ends no
    actor: a child that calls an agent of its own works on.

    Returns:
        Whether the fact ends its actor.

    """
    return isinstance(payload, event_actor.ActorFinished) or (
        isinstance(payload, event_actor.ActorAssignmentFinished)
        and not payload.by_assigner
        and role != messaging.ActorRole.LEAD
    )


def _actor_identity_change(
    actor: actor_state.ActorFacts,
    event: event_base.CanonicalEvent[event_base.EventPayload],
    payload: event_base.EventPayload,
) -> actor_state.ActorFacts | None:
    if isinstance(payload, event_actor.ActorNameChanged):
        return replace(actor, name=payload.name)
    if isinstance(payload, event_actor.ActorDescriptionChanged):
        return replace(actor, description=payload.description)
    if ends_actor(payload, actor.role):
        return replace(actor, state=lifecycle.LifecycleState.FINISHED, finished_at=event.happened_at)
    if isinstance(payload, event_actor.ActorAssignmentStarted):
        return replace(actor, state=lifecycle.LifecycleState.RUNNING, finished_at=None)
    return None


def _finish_all_actors(
    aggregate_state: contract.AggregateState,
    finished_at: float,
) -> contract.AggregateState:
    finished_actors = {
        actor_id: actor_end.ended_with_session(actor, finished_at)
        for actor_id, actor in aggregate_state.actors.items()
    }
    return aggregate_state.with_actors(finished_actors)


def _start_actor(
    aggregate_state: contract.AggregateState,
    event: event_base.CanonicalEvent[event_base.EventPayload],
    payload: event_actor.ActorStarted,
) -> contract.AggregateState:
    existing = aggregate_state.actor(event.actor_id)
    born = actor_state.ActorFacts(
        session_id=event.session_id,
        actor_id=event.actor_id,
        role=payload.role,
        name=payload.name,
        state=lifecycle.LifecycleState.RUNNING,
        parent_actor_id=event.parent_actor_id,
        started_at=event.happened_at,
    )
    if existing is None:
        return aggregate_state.with_actor(born)
    # An actor announced twice — two raw event streams both saying so —
    # keeps everything already folded about it and only reopens. A source
    # can know less: a hook sees a subagent before its sidecar tells that it
    # is a teammate, or that another subagent started it. So a later start
    # corrects a child role and a lead parent.
    corrected = replace(
        existing,
        role=_exact_role(existing.role, payload.role),
        parent_actor_id=_exact_parent(aggregate_state, existing, event.parent_actor_id),
    )
    if actor_end.started_before_finish(existing, event.happened_at):
        return aggregate_state.with_actor(corrected)
    return aggregate_state.with_actor(replace(
        corrected,
        state=lifecycle.LifecycleState.RUNNING,
        finished_at=None,
    ))


def _exact_role(known: messaging.ActorRole, announced: messaging.ActorRole) -> messaging.ActorRole:
    return announced if (known, announced) == (CHILD, TEAMMATE) else known


def _exact_parent(
    aggregate_state: contract.AggregateState,
    existing: actor_state.ActorFacts,
    announced: ids.ActorId | None,
) -> ids.ActorId | None:
    parent = aggregate_state.actor(existing.parent_actor_id) if existing.parent_actor_id else None
    if announced is None or parent is None or parent.role != messaging.ActorRole.LEAD:
        return existing.parent_actor_id
    return announced
