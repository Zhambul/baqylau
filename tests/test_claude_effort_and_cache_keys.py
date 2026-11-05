# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.317 and 2.1.318 records that the strict models refused.

Claude Code 2.1.318 adds `promptCacheRequested` to each assistant record. The
strict assistant record model refused the key, so each reply and each tool
call of the transcript was a failed translation, and the web dashboard showed
no reply (live, 2026-11-05: 341 records, 32 records in session 7c29af3e).

Claude Code 2.1.317 adds `pickedEffortModel` to the sidecar of a subagent. The
strict sidecar model refused the key, so the subagent stayed unread (live,
2026-11-03: 8 sidecars; e2e, 2026-11-05: 7 subagent scenarios).
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from domain.messaging import MessageRole
from harness.impl.claude_code.canonical import record_documents
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

REPLY_TEXT = "No. The adapter cannot issue freespins."
SHOWN_REPLY = TextContent(REPLY_TEXT, MediaType.TEXT_MARKDOWN)
# The keys of a live Claude Code 2.1.318 reply record, with a short text.
REPLY = json.dumps({
    "parentUuid": "f1038495-5f2b-4413-a27e-5d52167b5e18",
    "isSidechain": False,
    "message": {
        "model": "claude-opus-5-5",
        "id": "msg_011CgjmyP6DuAVGUXbpCixQn",
        "type": "message",
        "role": "assistant",
        "content": [{"type": "text", "text": REPLY_TEXT}],
        "container": None,
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "stop_details": None,
        "usage": {"input_tokens": 2, "output_tokens": 772},
        "input_transformations": [],
        "diagnostics": None,
        "context_management": None,
    },
    "apiBlockIndex": 1,
    "requestId": "req_011CgjmyNnN2kjhEz6fy4tm5",
    "requestRef": "cfea8dec-b288-4eff-94ed-2d04ae659b2f",
    "requestedModel": "claude-opus-5-5",
    "promptCacheRequested": "1h",
    "type": "assistant",
    "uuid": "3ee1710f-01f9-4233-8ab5-5615e2dd82de",
    "timestamp": "2026-11-05T12:24:43.275Z",
    "effort": "medium",
    "perTurnEffort": "medium",
    "userType": "external",
    "entrypoint": "cli",
    "version": "2.1.318",
})


def test_a_reply_with_a_cache_key_is_shown() -> None:
    """Show the reply of a Claude Code 2.1.318 record as an assistant message."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(REPLY))

    messages = [created.payload for created in payloads(translation, MessageCreated)]
    shown = [(message.role, message.content) for message in messages]
    assert shown == [(MessageRole.ASSISTANT, SHOWN_REPLY)]


def test_a_sidecar_with_an_effort_model_is_read() -> None:
    """Read the sidecar that Claude Code 2.1.317 writes for a subagent (an e2e sidecar)."""
    sidecar = record_documents.AgentMetaFile.model_validate({
        "agentType": "general-purpose",
        "isBuiltIn": True,
        "launchedWithDefaults": True,
        "description": "e2e_prepare_colours",
        "toolUseId": "toolu_015vodQZGxbWYprVcarMXXFH",
        "spawnDepth": 1,
        "requestShape": "background",
        "requestNonInteractive": True,
        "pickedEffortModel": "claude-haiku-5-5",
        "finished": True,
    })

    assert sidecar.description == "e2e_prepare_colours"


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
