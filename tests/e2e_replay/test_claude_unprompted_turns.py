# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude Code turns that no typed prompt opens."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain.event_conversation import TurnFinished, TurnStarted
from domain.ids import ActorId, SessionId, TurnId
from domain.outcomes import Outcome
from harness.impl.claude_code.canonical.transcript_event_source import ClaudeTranscriptRawEventSource
from harness.models.raw_events import RawEventSourceContext
from tests.e2e_replay import claude_turn_checks as checks, claude_turn_support as support
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    from harness.models.raw_events import RawEvent

TEAMMATE_MESSAGE = "audit_claude_teammate_message.jsonl"
CHILD_NOTIFICATION = "audit_claude_child_notification.jsonl"
API_ERROR = "audit_claude_api_error.jsonl"
LEAD = ActorId(f"{support.SESSION_ID}:lead")
ANSWERS = ("answer-one", "answer-two")
AWAITING_RESPONSE = "awaiting_response"


# Harness limit: claude_code only. Only Claude Code delivers teammate messages in its transcript.
@pytest.mark.parametrize("stop_first", [False, True])
def test_teammate_message_opens_a_lead_turn(*, stop_first: bool) -> None:
    """Open and finish a lead turn for its answer to a teammate message.

    The lead was idle. Claude Code gives it the message of a teammate, and the
    lead works on it. The message is not a prompt that the user typed, and it
    has the prompt id of the last typed prompt. The answer must still have a
    turn of its own.
    """
    application = ProviderGraph()
    support.process(application, support.session_start(TEAMMATE_MESSAGE))
    for record in support.transcript(TEAMMATE_MESSAGE):
        checks.process_with_stop(application, record, _stop(record), stop_first=stop_first)
    started, finished = checks.turn_ids(application)
    assert len(started) == len(ANSWERS)
    assert started <= finished
    assert checks.lead_status(application) == AWAITING_RESPONSE


# Harness limit: claude_code only. Only Claude Code names a finished subagent in a task notification.
def test_subagent_notice_opens_a_lead_turn() -> None:
    """Open the turn of the answer to a subagent notification on the lead.

    The transcript source gives the notification to the subagent, for the
    fact that ends its assignment. The lead answers the notification, so the
    turn belongs to the lead, and the subagent gets no turn.
    """
    application = ProviderGraph()
    support.process(application, support.session_start(CHILD_NOTIFICATION))
    source = ClaudeTranscriptRawEventSource(RawEventSourceContext(
        session_id=SessionId(support.SESSION_ID),
        lead_actor_id=LEAD,
        actor_id=LEAD,
        parent_actor_id=None,
        source_reference=str(support.FIXTURES / CHILD_NOTIFICATION),
    ))
    support.process(application, *source.read(None))
    started, finished = checks.turn_ids(application)
    assert _turn_actors(application) == {LEAD}
    assert len(started) == len(ANSWERS)
    assert started <= finished


# Harness limit: claude_code only. Only Claude Code writes an API error as a synthetic reply.
@pytest.mark.parametrize("hook_first", [False, True])
def test_api_error_finishes_its_turn(*, hook_first: bool) -> None:
    """Finish the turn of a prompt that failed with an API error.

    The StopFailure hook can arrive before the transcript has the prompt, and
    then no turn is open for it. The synthetic error reply ends the turn.
    """
    application = ProviderGraph()
    support.process(application, support.session_start(API_ERROR))
    records = support.transcript(API_ERROR)
    failure = support.hook({"hook_event_name": "StopFailure", "prompt_id": "prompt-one"}, "stop-failure")
    arrival = (failure, records[0]) if hook_first else (records[0], failure)
    support.process(application, *arrival, records[-1])
    started = checks.turn_ids(application)[0]
    assert started
    assert started <= _failed_turns(application)
    assert checks.lead_status(application) == AWAITING_RESPONSE


def _stop(record: RawEvent) -> RawEvent | None:
    answer = checks.answer_of(record, ANSWERS)
    if answer is None:
        return None
    return support.hook({"hook_event_name": "Stop", "prompt_id": "prompt-one"}, f"stop-{answer}")


def _failed_turns(application: ProviderGraph) -> set[TurnId | None]:
    failed: set[TurnId | None] = set()
    for event in support.events(application):
        if isinstance(event.payload, TurnFinished) and event.payload.outcome == Outcome.FAILED:
            failed.add(event.turn_id)
    return failed


def _turn_actors(application: ProviderGraph) -> set[ActorId]:
    return {event.actor_id for event in support.events(application) if isinstance(event.payload, TurnStarted)}
