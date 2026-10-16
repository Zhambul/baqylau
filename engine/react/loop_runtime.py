# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide reaction-loop runtime operations.

A tick reads one bounded page of committed facts, folds the page in memory,
and writes its read-model rows and the progress mark in ONE transaction. Only
after that commit do the side-effect reactions and the listeners run, one fact
at a time in cursor order. So a reaction reads a read model that has its fact,
and a page that fails to commit runs no side effect and does not move the mark.
"""

from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Protocol

from audit.failures import FailureContext
from domain import actor_state, event_base, ids as domain_ids
from domain.session_state import SessionFacts
from engine.react.loop_context import ReactionLoopContext
from engine.react.loop_materialization import AppliedFact
from engine.sessiondata import contract as sessiondata_contract
from engine.sessiondata.actor_batch import AppliedActorBatch
from extensions.models.interpretations import StoredCanonicalFact

REACTION_BATCH_SIZE = 500


def _notify_actor_batch(
    applied_actor_batch: AppliedActorBatch,
    listeners: tuple[sessiondata_contract.AppliedActorListener, ...],
    audit_failure: Callable[[str, FailureContext], None],
) -> None:
    for session_id, actors in applied_actor_batch.actors.items():
        for listener in listeners:
            try:
                listener.applied(session_id, tuple(actors.values()))
            except Exception:  # noqa: BLE001 - Record each listener failure and continue other listeners.
                audit_failure(type(listener).__name__, FailureContext(session_id=session_id))


@dataclass(frozen=True)
class _Tick:
    """What one tick consumed, and whether its page ended at the history head.

    A fact that commits after the page read sends its own canonical notice, so
    a drain does not read one more page to find that it is empty.
    """

    facts: int
    at_head: bool


def _ends_at_head(canonical_facts: Sequence[StoredCanonicalFact], head: int) -> bool:
    return not canonical_facts or canonical_facts[-1].cursor >= head


class _ReactionLoopRuntimeContext(ReactionLoopContext, Protocol):
    def tick(
        self,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...] | None = None,
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> int:
        """React to and materialize one event batch."""

    def _tick(
        self,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...] | None = None,
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> _Tick:
        """Commit one page of facts and run its side effects."""

    def _commit_page(
        self,
        canonical_facts: Sequence[StoredCanonicalFact],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> tuple[AppliedFact, ...]:
        """Fold and commit one page of facts."""

    def _react(self, canonical_event: event_base.CanonicalEvent[event_base.EventPayload]) -> None:
        """Apply side-effect reactions."""

    def _tell_sessions(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_facts: SessionFacts | None,
    ) -> None:
        """Tell the session listeners the row that one fact made."""

    def _announce(
        self,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...],
        session_id: domain_ids.SessionId,
        actors: tuple[actor_state.ActorFacts, ...],
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
    ) -> None:
        """Notify listeners after a committed change."""

    def _audit_failure(self, where: str, failure_context: FailureContext) -> None:
        """Record a recoverable failure."""


class ReactionLoopRuntime:
    """Provide reaction-loop runtime operations."""

    def tick(
        self: _ReactionLoopRuntimeContext,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...] | None = None,
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> int:
        """Commit one page of facts, then run the side effects of its core facts.

        Returns:
            The number of mixed facts consumed by the core read model.

        """
        return self._tick(listeners, core_transform).facts

    def drain(
        self: _ReactionLoopRuntimeContext,
        cancelled: Callable[[], bool],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> int:
        """Fold ready history before announcing the final display state.

        A core transform from the captured batch changes each proposal before it commits.

        Returns:
            The number of processed events across all batches.

        """
        batch = AppliedActorBatch()
        total = 0
        with self.dependencies.changes.batch(), ExitStack() as cleanup:
            cleanup.callback(_notify_actor_batch, batch, self.dependencies.listeners, self._audit_failure)
            while not cancelled():
                consumed = self._tick((batch,), core_transform)
                total += consumed.facts
                if consumed.at_head:
                    break
        return total

    def rebuild(self: _ReactionLoopRuntimeContext) -> int:
        """Rebuild the read model with the writers only: no reaction, no listener.

        Returns:
            The number of stored events used for the rebuild.

        """
        repository = self.dependencies.canonical_fact_reader
        session_data = self.dependencies.session_data_repository
        session_data.clear()
        total = 0
        while True:
            page = repository.current_fact_page(session_data.progress(), REACTION_BATCH_SIZE)
            self._commit_page(page.facts)
            total += len(page.facts)
            if _ends_at_head(page.facts, page.head):
                return total

    def _tick(
        self: _ReactionLoopRuntimeContext,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...] | None = None,
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> _Tick:
        page = self.dependencies.canonical_fact_reader.current_fact_page(
            self.dependencies.session_data_repository.progress(), REACTION_BATCH_SIZE,
        )
        committed = self._commit_page(page.facts, core_transform)
        applied_listeners = self.dependencies.listeners if listeners is None else listeners
        for fact in committed:
            changes = fact.fact_changes
            self._react(fact.canonical_event)
            self._tell_sessions(fact.canonical_event, fact.session)
            self._announce(applied_listeners, changes.session_id, changes.changes.actors, fact.canonical_event)
        return _Tick(len(page.facts), at_head=_ends_at_head(page.facts, page.head))
