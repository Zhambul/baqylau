# Copyright (c) 2026 Zhambyl Yermagambet
"""Actor status writer."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, override

from domain import (
    actor_state,
    event_conversation,
    event_resource,
    event_session,
    event_shell,
    event_telemetry,
    event_work,
    outcomes,
)
from engine.sessiondata import actor_end, contract

if TYPE_CHECKING:
    from domain import event_base

from engine.sessiondata.actor_status_attention import _assignment_status, _attention_status, _shown_waiting
from engine.sessiondata.actor_status_background import _added, _shell_started, _with_background, _without_background
from engine.sessiondata.actor_status_work import (
    _finished_turn_actor,
    _is_finished_work,
    _is_new_actor,
    _status_after_work_settled,
)


class StatusWriter(contract.SessionDataWriter):
    """The one word an actor's tab colour and list row are painted from.

    A replay, not a rule engine: the last fact wins, and the ORDER of the
    branches below is the whole semantics. Keep active shell waits separate
    from background commands. A wait can time out before the command ends.

    The one asymmetry worth naming: a command's finish does NOT end background
    work. A background job's launch reports finished immediately, while its
    output still flows, so ending it there emptied the set before a turn could
    ever end on it — which is how `awaiting_background` became unreachable and a
    session with a job still running read as idle. `shell.output_finished` is
    what ends background work.
    """

    @override
    def write(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        aggregate_state: contract.AggregateState,
    ) -> contract.AggregateState:
        """Write the current actor status.

        Returns:
            The aggregate state.

        """
        event = canonical_event
        payload = event.payload
        actor = aggregate_state.actor(event.actor_id)
        if actor is None:
            return aggregate_state
        early_actor = _early_status_actor(actor, payload)
        if early_actor is None:
            state = _late_status(aggregate_state, event, actor, payload)
        else:
            state = aggregate_state.with_actor(early_actor)
        return actor_end.finished_without_status(_shown_waiting(state, event.actor_id))


def _early_status_actor(
    actor: actor_state.ActorFacts, payload: event_base.EventPayload,
) -> actor_state.ActorFacts | None:
    if isinstance(payload, event_session.SessionStarted) or _is_new_actor(payload, actor):
        return replace(actor, status=actor_state.ActorStatus.IDLE)
    # The turn start, not the prompt, starts the work. A prompt can open no
    # turn, for example a local command that sends no model request.
    if isinstance(payload, event_conversation.TurnStarted):
        return replace(actor, status=actor_state.ActorStatus.THINKING)
    if isinstance(payload, event_conversation.ReasoningCreated):
        return replace(actor, status=actor_state.ActorStatus.WORKING)
    return _execution_status_actor(actor, payload)


def _execution_status_actor(
    actor: actor_state.ActorFacts, payload: event_base.EventPayload,
) -> actor_state.ActorFacts | None:
    if isinstance(payload, event_shell.ShellWaitChanged):
        return _shell_wait_changed(actor, payload)
    if isinstance(payload, event_shell.ShellStarted):
        return _shell_started(actor, payload)
    if isinstance(payload, (event_resource.SkillStarted, event_work.TaskChanged, event_work.TaskListChanged)):
        return replace(actor, status=actor_state.ActorStatus.EXECUTING)
    if isinstance(payload, event_shell.ShellBackgrounded):
        return _with_background(actor, payload.shell_id, counts_as_job=True)
    return None


def _shell_wait_changed(actor: actor_state.ActorFacts, wait: event_shell.ShellWaitChanged) -> actor_state.ActorFacts:
    waits = actor.shell_wait_ids_internal
    if wait.waiting:
        return replace(actor, shell_wait_ids_internal=_added(waits, wait.wait_id))
    if wait.wait_id not in waits:
        return actor
    remaining = tuple(key for key in waits if key != wait.wait_id)
    return replace(actor, shell_wait_ids_internal=remaining, status=_status_after_work_settled(actor))


def _late_status(
    aggregate_state: contract.AggregateState,
    event: event_base.CanonicalEvent[event_base.EventPayload],
    actor: actor_state.ActorFacts,
    payload: event_base.EventPayload,
) -> contract.AggregateState:
    attention_state = _attention_status(aggregate_state, actor, payload)
    if attention_state is not None:
        return attention_state
    assignment_state = _assignment_status(aggregate_state, event, actor, payload)
    if assignment_state is not None:
        return assignment_state
    if isinstance(payload, event_telemetry.CompactionStarted):
        return aggregate_state.with_actor(replace(actor, status=actor_state.ActorStatus.WORKING))
    if isinstance(payload, event_shell.ShellFinished) and payload.outcome != outcomes.Outcome.SUCCEEDED:
        actor = _without_background(actor, payload.shell_id)
    if isinstance(payload, event_telemetry.CompactionFinished) or _is_finished_work(payload):
        return aggregate_state.with_actor(
            replace(actor, status=_status_after_work_settled(actor)),
        )
    if isinstance(payload, (event_conversation.TurnFinished, event_conversation.TurnAborted)):
        state = aggregate_state.with_actor(_finished_turn_actor(actor))
    else:
        state = aggregate_state
    return state
