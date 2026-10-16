# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide reaction-loop read-model operations."""

import contextlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from audit.failures import FailureContext
from domain import actor_state, entries, event_base, events, ids as domain_ids, session_state
from engine.react import content_checks, fold
from engine.react.loop_context import ReactionLoopContext, event_context
from engine.sessiondata import contract as sessiondata_contract
from extensions.models.interpretations import StoredCanonicalFact
from repository.contract import session_data
from repository.contract.session_data_page import FactChanges


@dataclass(frozen=True)
class AppliedFact:
    """One core event of a page, its changes, and its session row as this event left it."""

    canonical_event: event_base.CanonicalEvent[event_base.EventPayload]
    fact_changes: FactChanges
    session: session_state.SessionFacts | None


def _event_cursor(canonical_event: event_base.CanonicalEvent[event_base.EventPayload]) -> int:
    if canonical_event.cursor is None:
        msg = "an event with no cursor was handed to the reaction loop"
        raise ValueError(msg)
    return canonical_event.cursor


def _state(
    repository: session_data.SessionDataRepository,
    session_id: domain_ids.SessionId,
) -> sessiondata_contract.AggregateState:
    stored = repository.read(session_id)
    if stored is None:
        return sessiondata_contract.AggregateState()
    actors = {actor.actor_id: actor for actor in stored.actors}
    return sessiondata_contract.AggregateState(session=stored.session, actors=actors)


def _committed_state(
    before: sessiondata_contract.AggregateState, changes: session_data.SessionDataChanges,
) -> sessiondata_contract.AggregateState:
    """Keep the in-batch state equal to the rows that the transaction commits.

    A dropped update keeps its row from before this event.

    Returns:
        The state before this event with the committed session and actor rows.

    """
    committed = before
    for actor in changes.actors:
        committed = committed.with_actor(actor)
    if changes.session is None:
        return committed
    return replace(committed, session=changes.session)


def _changed_actors(
    before: sessiondata_contract.AggregateState,
    after: sessiondata_contract.AggregateState,
) -> tuple[actor_state.ActorFacts, ...]:
    known = dict(before.actors)
    changed: list[actor_state.ActorFacts] = []
    for actor_id, actor in after.actors.items():
        if known.get(actor_id) != actor:
            changed.append(actor)
    return tuple(changed)


class _ReactionLoopMaterializationContext(ReactionLoopContext, Protocol):
    def _fold(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        states: dict[domain_ids.SessionId, sessiondata_contract.AggregateState],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> AppliedFact:
        """Fold one event into the states of its page."""

    def _fold_changes(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        states: dict[domain_ids.SessionId, sessiondata_contract.AggregateState],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> AppliedFact:
        """Fold one event and return its changes."""

    def _next_state(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        before: sessiondata_contract.AggregateState,
    ) -> sessiondata_contract.AggregateState:
        """Fold one event into an aggregate state."""

    def _audit_empty_body(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_entry: entries.SessionEntry,
    ) -> None:
        """Record an empty entry body."""

    def _audit_empty_bodies(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_entries: tuple[entries.SessionEntry, ...],
    ) -> None:
        """Record every empty entry body."""

    def _audit_failure(self, where: str, failure_context: FailureContext) -> None:
        """Record a recoverable failure."""


class ReactionLoopMaterialization:
    """Provide read-model materialization operations."""

    def _commit_page(
        self: _ReactionLoopMaterializationContext,
        canonical_facts: Sequence[StoredCanonicalFact],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> tuple[AppliedFact, ...]:
        """Fold a page of facts in memory, then commit the rows and the progress mark in one transaction.

        A page with no core fact moves only the checked extension progress.
        When a fold or the write fails, nothing of the page is written.

        Returns:
            Each committed core event with its changes, in cursor order.

        """
        if not canonical_facts:
            return ()
        last_cursor = canonical_facts[-1].cursor
        repository = self.dependencies.session_data_repository
        core_events = fold.core_events(canonical_facts)
        if not core_events:
            repository.advance_past_extensions(last_cursor)
            return ()
        states: dict[domain_ids.SessionId, sessiondata_contract.AggregateState] = {}
        folded = tuple(self._fold(canonical_event, states, core_transform) for canonical_event in core_events)
        try:
            repository.apply_page(tuple(applied.fact_changes for applied in folded), last_cursor)
        except Exception:
            self._audit_failure("session data", FailureContext(cursor=last_cursor))
            raise
        return folded

    def _fold(
        self: _ReactionLoopMaterializationContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        states: dict[domain_ids.SessionId, sessiondata_contract.AggregateState],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> AppliedFact:
        try:
            return self._fold_changes(canonical_event, states, core_transform)
        except Exception:
            self._audit_failure("session data", event_context(canonical_event))
            raise

    def _fold_changes(
        self: _ReactionLoopMaterializationContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        states: dict[domain_ids.SessionId, sessiondata_contract.AggregateState],
        core_transform: sessiondata_contract.CoreChangeTransform | None = None,
    ) -> AppliedFact:
        before = states.get(canonical_event.session_id) or _state(
            self.dependencies.session_data_repository,
            canonical_event.session_id,
        )
        after = self._next_state(canonical_event, before)
        session_entries = self.dependencies.session_entry_writer.entries(canonical_event)
        self._audit_empty_bodies(canonical_event, session_entries)
        changes = session_data.SessionDataChanges(
            entries=session_entries,
            session=None if after.session == before.session else after.session,
            actors=_changed_actors(before, after),
        )
        if core_transform is not None:
            changes = core_transform.transform(canonical_event, before, changes)
            after = _committed_state(before, changes)
        states[canonical_event.session_id] = after
        fact_changes = FactChanges(canonical_event.session_id, _event_cursor(canonical_event), changes)
        return AppliedFact(canonical_event, fact_changes, after.session)

    def _next_state(
        self: _ReactionLoopMaterializationContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        before: sessiondata_contract.AggregateState,
    ) -> sessiondata_contract.AggregateState:
        state = before
        for writer in self.dependencies.writers:
            state = writer.write(canonical_event, state)
        return state

    def _audit_empty_bodies(
        self: _ReactionLoopMaterializationContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_entries: tuple[entries.SessionEntry, ...],
    ) -> None:
        for session_entry in session_entries:
            self._audit_empty_body(canonical_event, session_entry)

    def _audit_empty_body(
        self: _ReactionLoopMaterializationContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_entry: entries.SessionEntry,
    ) -> None:
        if not content_checks.has_empty_required_body(session_entry):
            return
        context = FailureContext(
            session_id=canonical_event.session_id,
            event_id=canonical_event.event_id,
            cursor=canonical_event.cursor,
            entry_id=session_entry.entry_id,
            entry_type=session_entry.entry_type,
            event_type=events.EVENT_TYPES[type(canonical_event.payload)],
        )
        with contextlib.suppress(Exception):
            self.dependencies.audit_recorder.error(
                str(canonical_event.session_id),
                "entry fold (empty body)",
                context,
            )
