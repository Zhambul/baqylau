# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.317 to 2.1.319 records that the strict models refused.

Claude Code 2.1.318 adds `promptCacheRequested` to each assistant record. The
strict assistant record model refused the key, so each reply and each tool
call of the transcript was a failed translation, and the web dashboard showed
no reply (live, 2026-11-05: 341 records, 32 records in session 7c29af3e).

Claude Code 2.1.317 adds `pickedEffortModel` to the sidecar of a subagent. The
strict sidecar model refused the key, so the subagent stayed unread (live,
2026-11-03: 8 sidecars; e2e, 2026-11-05: 7 subagent scenarios).

Claude Code 2.1.319 adds `toolInputStreamMs` to the assistant record of a tool
call, and `failedResponseHadNoToolCall` to a synthetic error reply. The strict
assistant record model refused both keys, so the tool call, the result of the
tool call and the error reply were failed translations (live, 2026-11-06: the
first session on 2.1.319; e2e, 2026-11-06: 59 records, 25 of them "Login
expired" replies).
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated, TurnFinished
from domain.event_shell import ShellStarted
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

COMMAND = "bin/baqylau-automations finish automation-probe ok"
# The keys of a live Claude Code 2.1.319 tool call record, with a short usage.
TOOL_CALL = """
{"parentUuid": "e184f755-29bb-46ea-b0d0-5c35a188c8fb", "isSidechain": false,
 "message": {"model": "claude-haiku-5-5", "id": "msg_011Cgm52S1fJEsjW83z5p6od", "type": "message",
  "role": "assistant", "content": [{"type": "tool_use", "id": "toolu_01N4PKpezcWFKzoZTyebPYg6",
   "name": "Bash", "input": {"command": "bin/baqylau-automations finish automation-probe ok"},
   "caller": {"type": "direct"}}],
  "container": null, "stop_reason": "tool_use", "stop_sequence": null, "stop_details": null,
  "usage": {"input_tokens": 2, "output_tokens": 487}, "input_transformations": [], "diagnostics": null,
  "context_management": null},
 "apiBlockIndex": 2, "requestId": "req_011Cgm52RpzXSJ2D1vqWQtWX",
 "requestRef": "630e963d-9ce4-40d5-a4e6-c6e900656276", "requestedModel": "claude-haiku-5-5",
 "promptCacheRequested": "1h", "toolInputStreamMs": 341, "type": "assistant",
 "uuid": "facbd88d-1a7c-4497-b9f4-d0f6aa0daa57", "timestamp": "2026-11-06T04:48:50.676Z",
 "effort": "medium", "perTurnEffort": "medium", "userType": "external", "entrypoint": "cli",
 "version": "2.1.319"}
"""

LOGIN_TEXT = "Login expired · Please run /login"
# A live Claude Code 2.1.319 error reply, with a short usage.
LOGIN_ERROR = """
{"parentUuid": "5f97db47-d2e5-48a4-8a10-f78b9110db35", "isSidechain": false, "type": "assistant",
 "uuid": "d19c75cf-050c-45d5-a733-0952a1626dc9", "timestamp": "2026-11-06T05:37:19.534Z",
 "message": {"diagnostics": null, "id": "55095211-c90a-483c-b0e0-865b73a18069", "container": null,
  "model": "<synthetic>", "role": "assistant", "stop_details": null, "stop_reason": "stop_sequence",
  "stop_sequence": "", "type": "message", "usage": {"input_tokens": 0, "output_tokens": 0},
  "content": [{"type": "text", "text": "Login expired \u00b7 Please run /login"}], "context_management": null},
 "error": "authentication_failed", "isApiErrorMessage": true, "perTurnEffort": "low",
 "failedResponseHadNoToolCall": true, "session_id": "455964f3-a3ec-435e-b045-d2fd09b601c3",
 "userType": "external", "entrypoint": "cli", "cwd": "/private/tmp/baqylau-e2e-workspace0",
 "sessionId": "455964f3-a3ec-435e-b045-d2fd09b601c3", "version": "2.1.319", "gitBranch": "main"}
"""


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


def test_a_tool_call_with_a_stream_time_is_shown() -> None:
    """Show the command of a Claude Code 2.1.319 tool call record."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(TOOL_CALL))

    commands = [started.payload.command for started in payloads(translation, ShellStarted)]
    assert commands == [TextContent(COMMAND, MediaType.TEXT_PLAIN)]


def test_an_error_reply_is_shown() -> None:
    """Show the text of a Claude Code 2.1.319 error reply, and end its turn as failed."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(LOGIN_ERROR))

    messages = [created.payload.content for created in payloads(translation, MessageCreated)]
    outcomes = [finished.payload.outcome.value for finished in payloads(translation, TurnFinished)]
    assert messages == [TextContent(LOGIN_TEXT, MediaType.TEXT_MARKDOWN)]
    assert outcomes == ["failed"]


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
