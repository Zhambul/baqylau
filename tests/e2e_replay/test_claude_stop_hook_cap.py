# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Code turn that ended because a Stop hook blocked its end too many times.

In a live session (ec3ffab7, 2026-11-18), a goal Stop hook blocked the end of
the turn 9 times. Claude Code wrote the last Stop hook feedback, then the
warning "A hook blocked the turn from ending 9 consecutive times — overriding
and ending turn", and ended the turn. No reply and no Stop hook came. The turn
that the last feedback opened stayed open, so the session showed work for 6
minutes, and the next prompt joined that turn.
"""

import json

import pytest

from domain.actor_state import ActorStatus
from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated, TurnFinished, TurnStarted
from harness.models.raw_events import RawEvent
from tests.e2e_replay import claude_turn_checks as checks, claude_turn_support as support
from tests.provider_graph import ProviderGraph

STOP_HOOK_CAP = "audit_claude_stop_hook_cap.jsonl"
PROMPT_TWO = "prompt-two"


@pytest.mark.parametrize("stop_first", [True, False], ids=["stop-first", "reply-first"])
# Harness limit: claude_code only. Only Claude Code limits how often a Stop hook can block the end of a turn.
def test_the_block_cap_ends_the_feedback_turn(stop_first: bool) -> None:  # noqa: FBT001
    """Finish each turn of the feedback, and give the next prompt a turn of its own."""
    application = ProviderGraph()
    support.process(application, support.session_start(STOP_HOOK_CAP), _record("first-prompt"))
    first_stop = _stop("stop-one", active=False)
    checks.process_with_stop(application, _record("first-answer"), first_stop, stop_first=stop_first)
    support.process(application, _record("feedback-one"), _record("feedback-one-summary"))
    feedback_stop = _stop("stop-two", active=True)
    checks.process_with_stop(application, _record("feedback-answer"), feedback_stop, stop_first=stop_first)
    support.process(application, *(
        _record(uuid) for uuid in ("feedback-capped", "feedback-capped-summary", "block-cap", "goal-paused")
    ))
    support.process(application, _record("turn-duration"))

    assert _turns(application, TurnFinished) == _turns(application, TurnStarted)
    assert checks.lead_status(application) == ActorStatus.AWAITING_RESPONSE
    _assert_next_stop_ends_its_turn(application)


def _assert_next_stop_ends_its_turn(application: ProviderGraph) -> None:
    finished_before = _turns(application, TurnFinished)
    next_stop = _stop("stop-next", prompt_id=PROMPT_TWO, active=False)
    support.process(application, _record("next-prompt"), next_stop)
    assert _turns(application, TurnFinished) == [*finished_before, PROMPT_TWO]
    support.process(application, _record("next-answer"))
    assert _message_turn(application, "Remove the log context.") == PROMPT_TWO
    assert _message_turn(application, "NEXT_DONE") == PROMPT_TWO


def _record(uuid: str) -> RawEvent:
    records = support.transcript(STOP_HOOK_CAP)
    uuids = [json.loads(record.payload)["uuid"] for record in records]
    return records[uuids.index(uuid)]


def _stop(raw_event_id: str, *, active: bool, prompt_id: str = support.PROMPT_ONE) -> RawEvent:
    return support.hook({"hook_event_name": "Stop", "prompt_id": prompt_id, "stop_hook_active": active}, raw_event_id)


def _turns(application: ProviderGraph, payload_type: type) -> list[str | None]:
    return [event.turn_id for event in support.events(application) if isinstance(event.payload, payload_type)]


def _message_turn(application: ProviderGraph, text: str) -> str | None:
    for media_type in (MediaType.TEXT_PLAIN, MediaType.TEXT_MARKDOWN):
        content = TextContent(text, media_type)
        for event in support.events(application):
            if isinstance(event.payload, MessageCreated) and event.payload.content == content:
                return event.turn_id
    return None
