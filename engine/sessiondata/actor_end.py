# Copyright (c) 2026 Zhambyl Yermagambet
"""The end of an actor: its active time, its status, and what the end of its session takes away."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from domain import actor_state, lifecycle

if TYPE_CHECKING:
    from engine.sessiondata import contract


def closed_interval(statistics: actor_state.ActorStatistics, at: float) -> actor_state.ActorStatistics:
    """Add the open active interval to the active time, and close it.

    Returns:
        The statistics with no open interval.

    """
    if statistics.active_since_internal is None:
        return statistics
    return replace(
        statistics,
        active_seconds=statistics.active_seconds + max(0, at - statistics.active_since_internal),
        active_since_internal=None,
    )


def ended_with_session(actor: actor_state.ActorFacts, at: float) -> actor_state.ActorFacts:
    """End one actor because its session ended.

    Nothing of a finished session still runs or waits. So the actor has no
    open active time, no running shell or assignment, no open dialog and no
    status. A resume keeps the session id, and without this it waits for the
    work of the run that ended. An actor that finished before keeps its own
    finish time.

    Returns:
        The ended actor.

    """
    finished_at = actor.finished_at if actor.state == lifecycle.LifecycleState.FINISHED else at
    return replace(
        actor,
        state=lifecycle.LifecycleState.FINISHED,
        finished_at=finished_at,
        status=None,
        statistics=closed_interval(actor.statistics, at),
        background=replace(actor.background, running_shell_ids=()),
        pending_attention_internal=(),
        running_assignment_ids_internal=(),
    )


def finished_without_status(aggregate_state: contract.AggregateState) -> contract.AggregateState:
    """Show no state for a finished actor, as for a finished session.

    A record of a finished actor can come late, after the hook that ended it.
    The late end of its work can also come after the end of its session. Such
    a fact does not give the actor a state again. Only a fact that starts the
    actor again does, because the actor writer runs first and makes the actor
    run again.

    Returns:
        The aggregate state.

    """
    finished_actors = {
        actor_id: replace(actor, status=None)
        for actor_id, actor in aggregate_state.actors.items()
        if actor.state == lifecycle.LifecycleState.FINISHED and actor.status is not None
    }
    return aggregate_state.with_actors(finished_actors) if finished_actors else aggregate_state
