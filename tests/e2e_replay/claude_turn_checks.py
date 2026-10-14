# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude Code answers with their Stop hooks, and read the turns that they leave."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.event_conversation import TurnFinished, TurnStarted
from domain.ids import SessionId
from tests.e2e_replay import claude_turn_support as support

if TYPE_CHECKING:
    from collections.abc import Iterable

    from domain.actor_state import ActorStatus
    from domain.ids import TurnId
    from harness.models.raw_events import RawEvent
    from tests.provider_graph import ProviderGraph

type TurnIds = set[TurnId | None]


def answer_of(record: RawEvent, answers: Iterable[str]) -> str | None:
    """Find which of the named answers a transcript record is.

    Returns:
        The record name of the answer, or None for another record.

    """
    for uuid in answers:
        if f'"uuid":"{uuid}"'.encode() in record.payload:
            return uuid
    return None


def process_with_stop(application: ProviderGraph, record: RawEvent, stop: RawEvent | None, *, stop_first: bool) -> None:
    """Process a transcript record and the Stop hook of the answer that it is, in the given order."""
    ordered = (stop, record) if stop_first else (record, stop)
    present = [raw_event for raw_event in ordered if raw_event is not None]
    support.process(application, *present)


def turn_ids(application: ProviderGraph) -> tuple[TurnIds, TurnIds]:
    """Read the turns that started and the turns that finished.

    Returns:
        The started turn ids and the finished turn ids.

    """
    started: TurnIds = set()
    finished: TurnIds = set()
    for fact in support.events(application):
        if isinstance(fact.payload, TurnStarted):
            started.add(fact.turn_id)
        if isinstance(fact.payload, TurnFinished) and fact.turn_id:
            finished.add(fact.turn_id)
    return started, finished


def lead_status(application: ProviderGraph) -> ActorStatus | None:
    """Read the status of the lead.

    Returns:
        The status of the lead actor.

    """
    state = application.session_data.read(SessionId(support.SESSION_ID))
    assert state is not None
    return next(actor.status for actor in state.actors if actor.parent_actor_id is None)
