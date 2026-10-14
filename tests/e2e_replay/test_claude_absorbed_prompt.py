# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a prompt that Claude Code gives to the running turn."""

from domain.content import TextContent
from domain.event_conversation import MessageCreated, TurnAborted, TurnStarted
from tests.e2e_replay import claude_turn_support as support
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.provider_graph import ProviderGraph

DELIVERED_TEXT = "Check the result"
RUNNING_TURN = "prompt-one"


# Harness limit: claude_code only. Only Claude Code gives a typed prompt to the running turn.
def test_absorbed_prompt_stays_in_its_turn() -> None:
    """Keep a prompt that Claude Code gives to the running turn inside that turn.

    Claude Code 2.1.293 delivers a prompt that the user types during a turn
    as a queued command, and the turn goes on. That turn is not aborted, and
    no second turn starts.
    """
    application = replay("audit_claude_absorbed_prompt.jsonl", CLAUDE_CODE_HARNESS, "transcript")
    events = support.events(application)
    aborted = [event for event in events if isinstance(event.payload, TurnAborted)]
    started = [event.turn_id for event in events if isinstance(event.payload, TurnStarted)]
    assert not aborted
    assert started == [RUNNING_TURN]
    assert _turns_of_text(application, DELIVERED_TEXT) == [RUNNING_TURN]


def _turns_of_text(application: ProviderGraph, text: str) -> list[str | None]:
    return [
        event.turn_id
        for event in support.events(application)
        if isinstance(event.payload, MessageCreated) and event.payload.content == TextContent(text)
    ]
