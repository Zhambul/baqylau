# Copyright (c) 2026 Zhambyl Yermagambet
"""Empty the queued-message mirror when Claude Code delivers a queued prompt with files.

The queue kept the local paths in front of the text. Claude Code puts "@"
before each path, and it changes the path of an image to `[Image #1]`. So
the delivered prompt did not end with the queued text, and the mirror kept
the row until the session ended.
"""

from __future__ import annotations

import json

import pytest

from dashboard.services.queued_prompts import QueuedPromptCanonicalEventReaction
from domain import composer, ids
from domain.workspace import SessionWorkspace
from engine.interpret.translators import ControlTranslator
from harness.impl.claude_code.attachments import control_prompt_with_attachments
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models import controls, raw_events
from tests import control_effect_recording as recording, control_effect_sessions as control_sessions

SESSION = ids.SessionId("11111111-2222-3333-4444-555555555555")
LEAD = ids.ActorId(f"{SESSION}:lead")
TEXT = "Compare them."
IMAGE = controls.AttachmentReference("/work/marker.png", "marker.png", "image/png")
FILES = (
    controls.AttachmentReference("/work/a.txt", "a.txt", "text/plain"),
    controls.AttachmentReference("/work/b.txt", "b.txt", "text/plain"),
)
TYPE = "type"
# Claude Code records a pasted image as a block, and puts "[Image #1]" where
# its path was.
IMAGE_PROMPT = (
    {TYPE: "text", "text": f'[Image #1]Image attachment "marker.png":\n{TEXT}'},
    {TYPE: "image", "source": {TYPE: "base64", "media_type": "image/png", "data": "AA=="}},
)


class _Workspaces:
    def __init__(self) -> None:
        self.messages: list[composer.QueuedMessage] = []

    def find(self, session_id: ids.SessionId) -> SessionWorkspace:
        return SessionWorkspace(session_id, queue=composer.ComposerQueue(tuple(self.messages), "harness"))

    def remove_queued_message(self, _session_id: ids.SessionId, request_id: ids.RequestId) -> None:
        self.messages = [message for message in self.messages if message.request_id != request_id]

    def enqueue_composer_message(
        self, _session_id: ids.SessionId, message: composer.QueuedMessage, _origin: str,
    ) -> None:
        self.messages.append(message)


@pytest.mark.parametrize(
    ("attachments", "delivered"),
    [
        ((IMAGE,), IMAGE_PROMPT),
        # The Claude control types the paths first, as "@" mentions.
        (FILES, control_prompt_with_attachments(TEXT, FILES)),
    ],
)
def test_delivered_files_leave_the_mirror(
    attachments: tuple[controls.AttachmentReference, ...], delivered: object,
) -> None:
    """Remove a queued prompt with files when Claude Code delivers it."""
    workspaces = _Workspaces()
    reaction = QueuedPromptCanonicalEventReaction(workspaces)
    _queue(reaction, controls.SendText(SESSION, ids.RequestId("web-one"), TEXT, attachments))
    assert [message.text for message in workspaces.messages] == [TEXT]

    record: dict[str, object] = {
        TYPE: "user", "uuid": "user-one", "promptId": "prompt-one", "sessionId": SESSION,
        "timestamp": "2026-10-14T10:00:00.000Z", "message": {"role": "user", "content": delivered},
    }
    for fact in ClaudeCanonicalTranslator().translate(_transcript_event(record)).canonical_events:
        reaction.react(fact)

    assert workspaces.messages == []


def _queue(reaction: QueuedPromptCanonicalEventReaction, send_text: controls.SendText) -> None:
    control_fixture = recording.control_effect_fixture(session=control_sessions.claude_session("transcript.jsonl"))
    control_fixture.recorder.message_queued(control_fixture.session, send_text)
    for fact in ControlTranslator().translate(control_fixture.raw_events.events[0]).canonical_events:
        reaction.react(fact)


def _transcript_event(record: dict[str, object]) -> raw_events.RawEvent:
    return raw_events.RawEvent(
        raw_event_id=ids.RawEventId("claude_code:transcript:one:1"),
        harness=ids.HarnessName("claude_code"), source_type="transcript", source_name="transcript.jsonl",
        source_position="1", session_id=SESSION, actor_id=LEAD, parent_actor_id=None,
        observed_at=1.0, encoding="jsonl", payload=json.dumps(record).encode(),
    )
