# Copyright (c) 2026 Zhambyl Yermagambet
"""Check two Claude Code assistant record keys before a live record has them.

The Claude Code 2.1.328, 2.1.329 and 2.1.330 binaries write `perTurnTiming`
on a reply when the model uses per-turn timing: the local time that Claude
Code sent with the request. They write `resendCannotCure: true` on an error
reply that a resend cannot repair, for example a billing error. No live
record and no e2e record has the keys yet (2026-11-23). Without them, the
strict assistant record model refuses each reply of such a model, and each
such error reply. Nothing reads the keys. The two records here are synthetic.
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from harness.impl.claude_code.canonical.record_transcript_entries import AssistantRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

REPLY_TEXT = "The tests pass."
REPLY = json.dumps({
    "parentUuid": "b50249cb-eb0a-4973-a6a8-732b007683e4", "isSidechain": False, "type": "assistant",
    "uuid": "46a41125-a4a6-4a65-ac09-526bd85a9f6f", "timestamp": "2026-11-23T03:12:28.083Z",
    "message": {
        "model": "claude-opus-5-5", "id": "msg_011Ch1ayEWKXEcMDLb5BBLDF", "type": "message", "role": "assistant",
        "content": [{"type": "text", "text": REPLY_TEXT}], "container": None, "stop_reason": "end_turn",
        "stop_sequence": None, "stop_details": None, "usage": {"input_tokens": 2, "output_tokens": 6},
        "diagnostics": None, "context_management": None,
    },
    "requestId": "req_011Ch1ayEKR3YuVPdUoocHKy", "effort": "high", "perTurnEffort": "high",
    "perTurnTiming": "2026-11-23T11:12:28+08:00", "madeBy": "model",
    "session_id": "688ec210-c603-4ae3-9d97-badaa4982009", "userType": "external", "entrypoint": "cli",
    "cwd": "/work/project", "sessionId": "688ec210-c603-4ae3-9d97-badaa4982009", "version": "2.1.330",
    "gitBranch": "main",
})


def test_a_reply_with_turn_timing_shows() -> None:
    """Show a reply that gives the time of its request."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(REPLY))

    messages = [created.payload.content for created in payloads(translation, MessageCreated)]
    assert messages == [TextContent(REPLY_TEXT, MediaType.TEXT_MARKDOWN)]


def test_an_error_reply_keeps_the_resend_mark() -> None:
    """Read an error reply that a resend cannot repair."""
    line = json.loads(REPLY) | {"isApiErrorMessage": True, "error": "billing_error", "resendCannotCure": True}

    record = AssistantRecord.model_validate(line)

    assert record.per_turn_timing == "2026-11-23T11:12:28+08:00"
    assert record.resend_cannot_cure is True


def _transcript_event(line: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0")
    return replace(event, source_position="0")
