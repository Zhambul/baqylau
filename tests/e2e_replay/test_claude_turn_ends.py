# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude Code turns that end in an unusual order."""

from domain.content import TextContent
from domain.event_base import CanonicalEvent, EventPayload
from domain.event_conversation import MessageCreated, TurnAborted, TurnStarted
from tests.e2e_replay import claude_turn_support as support
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CLAUDE_CODE_HARNESS

TRANSCRIPT_SOURCE = "transcript"


# Harness limit: claude_code only. Only Claude Code gives a typed prompt to the running turn.
def test_interrupt_after_absorbed_prompt() -> None:
    """Abort the interrupted turn, and start the next prompt in its own turn.

    Claude Code gives a prompt that the user types during a turn to that turn,
    and no interrupt marker follows it. A later interrupt belongs to the turn
    that it interrupts.
    """
    application = replay("audit_claude_absorbed_then_interrupt.jsonl", CLAUDE_CODE_HARNESS, TRANSCRIPT_SOURCE)
    events = support.events(application)
    aborted = [event.turn_id for event in events if isinstance(event.payload, TurnAborted)]
    started = [event.turn_id for event in events if isinstance(event.payload, TurnStarted)]
    answer = next(event for event in events if _text(event) == "The short job is done.")
    assert "prompt-two" in aborted
    assert "prompt-three" in started
    assert answer.turn_id == "prompt-three"


def _text(event: CanonicalEvent[EventPayload]) -> str | None:
    if isinstance(event.payload, MessageCreated) and isinstance(event.payload.content, TextContent):
        return event.payload.content.text
    return None
