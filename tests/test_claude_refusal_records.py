# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the safety refusal records of Claude Code 2.1.309 that the strict models refused.

When a safety classifier stops a response, Claude Code 2.1.309 writes a meta
note to the model with `refusedMessageId`, and a `model_refusal_fallback`
system record with `scope` and `retractedMessageUuids`. The strict record
models refused the new keys, so each record was a failed translation (live,
2026-10-23: 5 records in 1 session).
"""

import json
from dataclasses import replace

from domain.event_conversation import MessageCreated
from domain.messaging import MessageRole
from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

TYPE = "type"
# The keys of two live Claude Code 2.1.309 records, with short texts.
REFUSAL_NOTE = json.dumps({
    TYPE: "user",
    "uuid": "note-record",
    "timestamp": "2026-10-23T11:22:32.245Z",
    "isMeta": True,
    "turnCompanion": True,
    "refusedMessageId": "msg_011CgK5iwB7XfwfUchAnTJMh",
    "message": {"role": "user", "content": "Your response above was stopped by a safety classifier."},
})
REFUSAL_FALLBACK = json.dumps({
    TYPE: "system",
    "subtype": "model_refusal_fallback",
    "uuid": "fallback-record",
    "timestamp": "2026-10-23T11:26:27.034Z",
    "content": "Opus 4.8 is answering instead.",
    "level": "warning",
    "trigger": "refusal",
    "direction": "retry",
    "scope": "session",
    "originalModel": "claude-opus-5-5",
    "fallbackModel": "claude-opus-4-8",
    "requestId": "req_011CgK62ABS1RFxetzG1oDqE",
    "apiRefusalCategory": "cyber",
    "apiRefusalExplanation": "This request triggered restrictions.",
    "retractedMessageUuids": [],
    "refusedUserMessageUuid": "4d817302-81e5-491e-aff9-fa0abf851f2e",
    "isMeta": False,
})


def test_refusal_note_is_a_system_message() -> None:
    """Show the note that a safety classifier stopped the response as a system message."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(REFUSAL_NOTE))

    roles = [created.payload.role for created in payloads(translation, MessageCreated)]
    assert roles == [MessageRole.SYSTEM]


def test_refusal_fallback_has_no_fact() -> None:
    """Translate the record of the fallback model as a record with no fact."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(REFUSAL_FALLBACK))

    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
