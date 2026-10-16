# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide reaction-loop side-effect operations.

They run only after the page of their facts committed, so each side effect
sees the read model that its fact made.
"""

from typing import Protocol

from audit.failures import FailureContext
from domain import actor_state, event_base, ids as domain_ids
from domain.session_state import SessionFacts
from engine.react.loop_context import ReactionLoopContext, event_context
from engine.sessiondata import contract as sessiondata_contract


class _ReactionLoopEffectsContext(ReactionLoopContext, Protocol):
    def _audit_failure(self, where: str, failure_context: FailureContext) -> None:
        """Record a recoverable failure."""


class ReactionLoopEffects:
    """Provide side-effect reaction operations."""

    def _react(
        self: _ReactionLoopEffectsContext, canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
    ) -> None:
        for reaction in self.dependencies.reactions:
            try:
                reaction.react(canonical_event)
            except Exception:  # noqa: BLE001 -- Record one failed reaction and let the other reactions run.
                self._audit_failure(type(reaction).__name__, event_context(canonical_event))
        try:
            reactors = self.dependencies.harness_registry.plugin(canonical_event.harness).reactors
        except Exception:  # noqa: BLE001 -- Record plugin lookup failures without stopping the event worker.
            self._audit_failure("harness lookup", event_context(canonical_event))
            return
        context = self.dependencies.harness_reactor_context
        if context is None:
            if reactors:
                self._audit_failure("harness reactor context", event_context(canonical_event))
            return
        for reactor in reactors:
            try:
                reactor.react(canonical_event, context)
            except Exception:  # noqa: BLE001 -- Isolate each harness reactor and record its failure.
                self._audit_failure(type(reactor).__name__, event_context(canonical_event))

    def _tell_sessions(
        self: _ReactionLoopEffectsContext,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        session_facts: SessionFacts | None,
    ) -> None:
        for listener in self.dependencies.session_listeners:
            try:
                listener.applied(canonical_event, session_facts)
            except Exception:  # noqa: BLE001 -- Audit one listener failure and continue with other listeners.
                self._audit_failure(type(listener).__name__, event_context(canonical_event))

    def _announce(
        self: _ReactionLoopEffectsContext,
        listeners: tuple[sessiondata_contract.AppliedActorListener, ...],
        session_id: domain_ids.SessionId,
        actors: tuple[actor_state.ActorFacts, ...],
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
    ) -> None:
        if not actors:
            return
        for listener in listeners:
            try:
                listener.applied(session_id, actors)
            except Exception:  # noqa: BLE001 -- Audit one listener failure and continue with other listeners.
                self._audit_failure(type(listener).__name__, event_context(canonical_event))

    def _audit_failure(self: _ReactionLoopEffectsContext, where: str, failure_context: FailureContext) -> None:
        self.failures.record(where, failure_context)
