# Copyright (c) 2026 Zhambyl Yermagambet
"""Actor usage."""

from __future__ import annotations

from dataclasses import astuple, replace
from operator import lt
from typing import TYPE_CHECKING, override

from domain import (
    actor_state,
    event_telemetry,
)
from engine.sessiondata import contract

if TYPE_CHECKING:
    from decimal import Decimal

    from domain import event_base
    from domain.usage import TokenUsage


class UsageWriter(contract.SessionDataWriter):
    """Tokens and money, cumulatively.

    A harness reports usage either as a running total or as one response's
    share, and it says which — so a total REPLACES the total of its run and a
    share ADDS, and treating them alike is how a session's cost silently
    doubles.
    """

    @override
    def write(
        self,
        canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
        aggregate_state: contract.AggregateState,
    ) -> contract.AggregateState:
        """Write actor usage totals.

        Returns:
            The aggregate state.

        """
        payload = canonical_event.payload
        if not isinstance(payload, event_telemetry.UsageReported):
            return aggregate_state
        actor = aggregate_state.actor(canonical_event.actor_id)
        if actor is None:
            return aggregate_state
        usage = actor.usage
        if payload.cumulative:
            usage = _with_total(usage, payload.tokens)
        else:
            usage = replace(usage, tokens=usage.tokens + payload.tokens)
        cost = _cost(
            usage.cost_in_usd,
            payload.cost_in_usd,
            cumulative=payload.cumulative,
        )
        return aggregate_state.with_actor(replace(actor, usage=replace(usage, cost_in_usd=cost)))


def _with_total(usage: actor_state.ActorUsage, token_usage: TokenUsage) -> actor_state.ActorUsage:
    """Return the usage with a running total of the current run.

    A harness can resume a session in the same source, and the running
    total of the new run starts again at zero. A total below the last total
    starts a new run, and the earlier runs stay as its base.

    Returns:
        The usage with the new total.

    """
    base = usage.cumulative_base_internal
    if _below(base + token_usage, usage.tokens):
        base = usage.tokens
    return replace(usage, tokens=base + token_usage, cumulative_base_internal=base)


def _below(token_usage: TokenUsage, known_token_usage: TokenUsage) -> bool:
    return any(map(lt, astuple(token_usage), astuple(known_token_usage)))


def _cost(
    known: Decimal | None,
    reported: Decimal | None,
    *,
    cumulative: bool,
) -> Decimal | None:
    if reported is None:
        return known
    if cumulative or known is None:
        return reported
    return known + reported
