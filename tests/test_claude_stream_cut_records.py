# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code error reply for a stream that stopped.

When the stream of a reply stops, Claude Code writes a synthetic error reply
with `streamCutCause`. The 2.1.328, 2.1.329 and 2.1.330 binaries write the
key. The e2e found it first on 2.1.330, when the computer slept during a
reply. The strict assistant record model refused the key, so the error reply
was a failed translation (e2e, 2026-11-21: 2 records, 4 scenarios; live,
2026-11-21: 1 record). The same code also writes `streamCutError` and
`streamWatchdogGaveUp`. `isApiErrorMessage` already marks the reply, so
nothing reads the new keys.
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated, TurnFinished
from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_transcript_entries import AssistantRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

SLEPT_TEXT = "API Error: Your computer went to sleep mid-response. The response above may be incomplete."
# The keys of a live Claude Code 2.1.330 error reply, with a short folder.
SLEPT_REPLY = """
{"parentUuid": "5d8701dd-fdd9-4f11-bb76-8a3d64907951", "isSidechain": false, "type": "assistant",
 "uuid": "45cb5ecc-3039-4cb7-ada6-007c20c1770e", "timestamp": "2026-11-20T23:18:42.990Z",
 "message": {"diagnostics": null, "id": "79ee0eb7-25bd-4487-b895-3692c6d13127", "container": null,
  "model": "<synthetic>", "role": "assistant", "stop_details": null, "stop_reason": "tool_use",
  "stop_sequence": null, "type": "message",
  "usage": {"output_tokens_details": null, "input_tokens": 0, "output_tokens": 0,
   "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
   "server_tool_use": {"web_search_requests": 0, "web_fetch_requests": 0}, "service_tier": null,
   "cache_creation": {"ephemeral_1h_input_tokens": 0, "ephemeral_5m_input_tokens": 0},
   "inference_geo": null, "iterations": null, "speed": null, "fallback_credit": null},
  "content": [{"type": "text",
   "text": "API Error: Your computer went to sleep mid-response. The response above may be incomplete."}],
  "context_management": null},
 "apiError": "computer_slept", "error": "server_error", "isApiErrorMessage": true,
 "streamCutCause": "stream_suspended", "madeBy": "model",
 "session_id": "2ab8536f-7830-47fd-82f4-7bed2c6b4d0c", "userType": "external", "entrypoint": "cli",
 "cwd": "/tmp/workspace", "sessionId": "2ab8536f-7830-47fd-82f4-7bed2c6b4d0c",
 "version": "2.1.330", "gitBranch": "main"}
"""


def test_the_error_reply_keeps_the_cause() -> None:
    """Read the cause of a live Claude Code 2.1.330 error reply."""
    record = AssistantRecord.model_validate_json(SLEPT_REPLY)

    assert record.stream_cut_cause == "stream_suspended"


def test_the_error_reply_shows_and_fails_the_turn() -> None:
    """Show the text of a live Claude Code 2.1.330 error reply, and fail its turn."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(SLEPT_REPLY))

    messages = [created.payload.content for created in payloads(translation, MessageCreated)]
    outcomes = [finished.payload.outcome.value for finished in payloads(translation, TurnFinished)]
    assert translation.decision == RecordedTranslationDecision.TRANSLATED
    assert messages == [TextContent(SLEPT_TEXT, MediaType.TEXT_MARKDOWN)]
    assert outcomes == ["failed"]


def test_the_server_error_reply_keeps_its_keys() -> None:
    """Read the API error and the watchdog mark of an error reply.

    This record is synthetic: the e2e and the live sessions show only
    "stream_suspended". The Claude Code 2.1.330 binary adds `streamCutError`
    (an API error object) to a "server_error" cause, and adds
    `streamWatchdogGaveUp: true` when the stream watchdog stopped the reply.
    """
    line = json.loads(SLEPT_REPLY)
    line |= {
        "streamCutCause": "server_error",
        "streamCutError": {
            "message": "Overloaded",
            "status": 529,
            "requestId": "req_011Ch1ayEKR3YuVPdUoocHKy",
            "formatted": "API Error: 529 Overloaded",
            "isNetworkDown": False,
            "rateLimits": None,
        },
        "streamWatchdogGaveUp": True,
    }

    record = AssistantRecord.model_validate(line)

    assert record.stream_cut_cause == "server_error"
    assert record.stream_cut_error is not None
    assert record.stream_watchdog_gave_up is True


def _transcript_event(line: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0")
    return replace(event, source_position="0")
