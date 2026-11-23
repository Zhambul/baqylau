# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Code Stop hook that came before the transcript record of its own prompt.

In the live e2e (2026-11-23, test_an_interrupt_starts_its_queued_prompt),
Claude Code answered a queued prompt after an interrupt at once. Its Stop hook
came 20 ms before the transcript had the queued prompt, the interrupt marker
and the answer. The Stop closed the interrupted turn, so the marker aborted
the queued turn, and the answer went to the interrupted turn.
"""

import json

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated, TurnAborted, TurnFinished
from harness.models.raw_events import RawEvent
from tests.e2e_replay import claude_turn_support as support
from tests.provider_graph import ProviderGraph

EARLY_STOP = "audit_claude_early_stop.jsonl"
PROMPT_TWO = "prompt-two"
PROMPT_THREE = "prompt-three"


# Harness limit: claude_code only. Only Claude Code gives a Stop hook with the prompt of its turn.
def test_an_early_stop_ends_the_queued_turn() -> None:
    """Abort the interrupted turn, and keep the answer in the queued turn."""
    application = ProviderGraph()
    support.process(application, support.session_start(EARLY_STOP))
    support.process(application, _record("first-prompt"), _record("first-call"))
    support.process(application, _stop(PROMPT_TWO, "stop-two"))
    support.process(application, _record("queued-prompt"), _record("interrupt-marker"), _record("queued-answer"))

    assert _turns(application, TurnAborted) == [support.PROMPT_ONE]
    assert _turns(application, TurnFinished) == [PROMPT_TWO]
    assert _answer_turn(application, "QUEUED_DONE") == PROMPT_TWO
    _assert_next_stop_ends_its_turn(application)


def test_a_stop_of_a_joined_prompt_stays_in_step() -> None:
    """Close the open turn with its answer when the Stop names a prompt that joined that turn.

    A prompt that comes while a turn is open joins that turn, so its id names
    no turn. Live, this came after a Stop hook feedback turn that Claude Code
    ended with no answer, before that end closed the turn
    (test_claude_stop_hook_cap.py).
    """
    application = ProviderGraph()
    support.process(application, support.session_start(EARLY_STOP), _record("first-prompt"))
    support.process(application, _stop("prompt-joined", "stop-joined"), _record("queued-answer"))

    assert _turns(application, TurnFinished) == [support.PROMPT_ONE]
    _assert_next_stop_ends_its_turn(application)


def _assert_next_stop_ends_its_turn(application: ProviderGraph) -> None:
    finished_before = _turns(application, TurnFinished)
    support.process(application, _record("third-prompt"), _stop(PROMPT_THREE, "stop-three"))
    assert _turns(application, TurnFinished) == [*finished_before, PROMPT_THREE]
    support.process(application, _record("third-answer"))
    assert _answer_turn(application, "THIRD_DONE") == PROMPT_THREE


def _record(uuid: str) -> RawEvent:
    records = support.transcript(EARLY_STOP)
    uuids = [json.loads(record.payload)["uuid"] for record in records]
    return records[uuids.index(uuid)]


def _stop(prompt_id: str, raw_event_id: str) -> RawEvent:
    return support.hook({"hook_event_name": "Stop", "prompt_id": prompt_id, "stop_hook_active": False}, raw_event_id)


def _turns(application: ProviderGraph, payload_type: type) -> list[str | None]:
    return [event.turn_id for event in support.events(application) if isinstance(event.payload, payload_type)]


def _answer_turn(application: ProviderGraph, text: str) -> str | None:
    content = TextContent(text, MediaType.TEXT_MARKDOWN)
    for event in support.events(application):
        if isinstance(event.payload, MessageCreated) and event.payload.content == content:
            return event.turn_id
    return None
