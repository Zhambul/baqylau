# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Code reply that has no text record."""

from domain.event_conversation import TurnFinished
from tests.e2e_replay import claude_turn_support as support
from tests.provider_graph import ProviderGraph

THINKING_REPLY = "audit_claude_thinking_then_text.jsonl"


# Harness limit: claude_code only. Only Claude Code writes one record for each block of a reply.
def test_textless_reply_finishes_its_turn() -> None:
    """Finish the turn of a reply that has only a thinking record.

    The Stop hook can be lost, so the record that ends the turn must finish it.
    """
    application = ProviderGraph()
    prompt, thinking = support.transcript(THINKING_REPLY)[:2]
    support.process(application, support.session_start(THINKING_REPLY), prompt, thinking)
    assert _finished(application) == [support.PROMPT_ONE]


def _finished(application: ProviderGraph) -> list[str | None]:
    return [event.turn_id for event in support.events(application) if isinstance(event.payload, TurnFinished)]
