# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Stop hook that blocks the answer to a monitor event."""

from types import MappingProxyType

import pytest

from harness.models.raw_events import RawEvent
from tests.e2e_replay import claude_turn_checks as checks, claude_turn_support as support
from tests.provider_graph import ProviderGraph

MONITOR_FEEDBACK = "audit_claude_monitor_feedback.jsonl"
PROMPT_IDS = MappingProxyType({
    "answer-one": "prompt-id-one",
    "answer-two": "prompt-id-two",
    "answer-three": "prompt-id-two",
})


# Harness limit: claude_code only. Only Claude Code has Stop hook feedback and monitor events.
@pytest.mark.parametrize("stop_first", [False, True])
def test_monitor_feedback_turn_finishes(*, stop_first: bool) -> None:
    """Finish the turn that Stop hook feedback opens after the answer to a monitor event.

    The answer to a monitor event opens the turn of the event's prompt, and
    no turn was open for it. The feedback has the same prompt id. Its turn must
    get a name of its own: with the name of the finished turn, its finish is a
    copy of the earlier finish, and the lead stays "thinking".
    """
    application = ProviderGraph()
    support.process(application, support.session_start(MONITOR_FEEDBACK))
    for record in support.transcript(MONITOR_FEEDBACK):
        checks.process_with_stop(application, record, _stop(record), stop_first=stop_first)
    started, finished = checks.turn_ids(application)
    assert started <= finished
    assert len(finished) == len(PROMPT_IDS)
    assert checks.lead_status(application) == "awaiting_response"


def _stop(record: RawEvent) -> RawEvent | None:
    answer = checks.answer_of(record, PROMPT_IDS)
    if answer is None:
        return None
    return support.hook(
        {"hook_event_name": "Stop", "prompt_id": PROMPT_IDS[answer], "stop_hook_active": answer == "answer-three"},
        f"stop-{answer}",
    )
