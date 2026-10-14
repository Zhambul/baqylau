# Copyright (c) 2026 Zhambyl Yermagambet
"""Empty the queued-message mirror when Claude Code gives the queue back to the input.

Escape, or the up arrow to edit, takes all queued prompts out of the Claude
Code queue (`popAll`), and the person can then send changed text. The mirror
kept the old row, because only a delivered prompt that ends with the queued
text removed it.
"""

from __future__ import annotations

import json

from dashboard.services.queued_prompts import QueuedPromptCanonicalEventReaction
from domain import composer, content, event_base, event_conversation, ids
from domain.workspace import SessionWorkspace
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models import raw_events

SESSION = ids.SessionId("11111111-2222-3333-4444-555555555555")
LEAD = ids.ActorId(f"{SESSION}:lead")
QUEUED = "reproduce it in e2e"
EDITED = "reproduce it in e2e and fix"
# The records of a real transcript: the person queued a prompt, took it back
# with the up arrow, and sent the edited text.
TIMES = ("2026-10-13T13:35:38.836Z", "2026-10-13T13:35:40.326Z", "2026-10-13T13:35:41.676Z")
PROMPT_TIME = "2026-10-13T13:35:45.000Z"


def _queue_operation(operation: str, timestamp: str, text: str) -> dict[str, object]:
    return {"type": "queue-operation", "operation": operation, "timestamp": timestamp, "sessionId": SESSION,
            "content": text}


RECORDS: tuple[dict[str, object], ...] = (
    _queue_operation("enqueue", TIMES[0], QUEUED),
    _queue_operation("popAll", TIMES[1], QUEUED),
    _queue_operation("enqueue", TIMES[2], EDITED),
    {"type": "user", "uuid": "user-one", "promptId": "prompt-one", "sessionId": SESSION,
     "timestamp": PROMPT_TIME, "message": {"role": "user", "content": EDITED}},
)


class _Workspaces:
    def __init__(self) -> None:
        self.messages = [composer.QueuedMessage(ids.RequestId("web-one"), QUEUED)]

    def find(self, session_id: ids.SessionId) -> SessionWorkspace:
        return SessionWorkspace(session_id, queue=composer.ComposerQueue(tuple(self.messages), "harness"))

    def remove_queued_message(self, _session_id: ids.SessionId, request_id: ids.RequestId) -> None:
        self.messages = [message for message in self.messages if message.request_id != request_id]

    def enqueue_composer_message(
        self, _session_id: ids.SessionId, message: composer.QueuedMessage, _origin: str,
    ) -> None:
        self.messages.append(message)


def test_returned_queue_empties_the_mirror() -> None:
    """Translate `popAll` to a fact that empties the mirror before the edited prompt arrives."""
    workspaces = _Workspaces()

    payloads = _react_to_records(QueuedPromptCanonicalEventReaction(workspaces))

    assert event_conversation.MessagesUnqueued(content.TextContent(QUEUED)) in payloads
    assert workspaces.messages == []


def _react_to_records(reaction: QueuedPromptCanonicalEventReaction) -> list[event_base.EventPayload]:
    translator = ClaudeCanonicalTranslator()
    payloads = []
    for position, record in enumerate(RECORDS, 1):
        for fact in translator.translate(_transcript_event(record, position)).canonical_events:
            reaction.react(fact)
            payloads.append(fact.payload)
    return payloads


def _transcript_event(record: dict[str, object], position: int) -> raw_events.RawEvent:
    return raw_events.RawEvent(
        raw_event_id=ids.RawEventId(f"claude_code:transcript:one:{position}"),
        harness=ids.HarnessName("claude_code"), source_type="transcript", source_name="transcript.jsonl",
        source_position=str(position), session_id=SESSION, actor_id=LEAD, parent_actor_id=None,
        observed_at=100.0 + position, encoding="jsonl", payload=json.dumps(record).encode(),
    )
