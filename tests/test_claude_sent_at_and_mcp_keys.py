# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.330 and 2.1.332 records that the strict model refused.

Claude Code 2.1.332 adds `sentAtMs` to a queued prompt and to a task notice:
the time when it was sent, in Unix milliseconds. The strict user record model
refused the key, so the dashboard did not show the queued prompt, and the turn
of the prompt did not start (e2e, 2026-11-25: 54 records in 7 failed and
50 errored scenarios).

Claude Code 2.1.330 adds `mcpCallNotReadOnly` to the result of an MCP tool call
that is not read-only (corpus: "no_hint"). The strict user record model refused
the key, so each Chrome tool result was a failed translation, and the feed did
not show the browser step (live, 2026-11-25: 14 records in session c13b5736).
The e2e did not write the key.
"""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from domain.event_resource import BrowserInteracted
from domain.messaging import MessageRole
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent, TranslationResult
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
USER = "user"
CONTENT = "content"
TEXT = "text"

QUEUED_TEXT = "Reply only with BROWSER_QUESTION_DISCUSSION."
SHOWN_QUEUED_TEXT = TextContent(QUEUED_TEXT, MediaType.TEXT_PLAIN)
# The keys of an e2e Claude Code 2.1.332 queued prompt record.
QUEUED_PROMPT = json.dumps({
    "parentUuid": "0d4e95f1-6177-486c-87bf-5ffbb26c0c72",
    "isSidechain": False,
    "promptId": "5bb2b1b7-7b66-4d72-a6b2-90df00159a61",
    TYPE: USER,
    "message": {"role": USER, CONTENT: QUEUED_TEXT},
    "uuid": "443e13f2-969a-44ec-a9ca-a323c8dc074d",
    "timestamp": "2026-11-25T01:55:49.391Z",
    "permissionMode": "bypassPermissions",
    "origin": {"kind": "human"},
    "promptSource": "queued",
    "sentAtMs": 1795571749053,
    "turnOrigin": "human",
    "turnPromptId": "5bb2b1b7-7b66-4d72-a6b2-90df00159a61",
    "turnPosition": {"promptIndex": 3, "turnIndex": 3},
    "sessionId": "c33ab310-28bf-47b3-8c6d-b283c765c0ef",
    "version": "2.1.332",
    "userType": "external",
    "entrypoint": "cli",
    "cwd": "/repo",
    "gitBranch": "main",
})

CALL_ID = "toolu_01CfWi47dwWnUyBUAoU8RPaZ"
CALL_RECORD_ID = "460e6480-9b21-4a71-9974-3d6e3a23b29f"
TABS = '{"availableTabs":[{"tabId":1875447653,"title":"New Tab","url":"chrome://newtab/"}]}'
CALL = json.dumps({
    TYPE: "assistant",
    "uuid": CALL_RECORD_ID,
    "timestamp": "2026-11-25T01:15:48.000Z",
    "message": {
        "id": "response-one",
        "role": "assistant",
        CONTENT: [{
            TYPE: "tool_use",
            "id": CALL_ID,
            "name": "mcp__claude-in-chrome__tabs_context_mcp",
            "input": {"createIfEmpty": True},
        }],
        "stop_reason": "tool_use",
    },
})
# The keys of a live Claude Code 2.1.330 MCP tool result record, with a short output.
MCP_RESULT = json.dumps({
    "parentUuid": CALL_RECORD_ID,
    "isSidechain": False,
    "promptId": "26f3e0b3-977d-4ccb-81fb-cd04286213a6",
    TYPE: USER,
    "message": {
        "role": USER,
        CONTENT: [{
            "tool_use_id": CALL_ID,
            TYPE: "tool_result",
            CONTENT: [{TYPE: TEXT, TEXT: TABS}],
        }],
    },
    "uuid": "9affe342-6733-4766-8f01-1f5d8b75cafc",
    "timestamp": "2026-11-25T01:15:49.040Z",
    "toolUseResult": [{TYPE: TEXT, TEXT: TABS}],
    "mcpCallNotReadOnly": "no_hint",
    "sourceToolAssistantUUID": CALL_RECORD_ID,
    "permissionDecision": {"decision": "accept", "source": "hook", "reasonType": "hook", "reasonCode": "other"},
    "sessionId": "c13b5736-033b-4292-b517-a1a6068c4767",
    "version": "2.1.330",
    "userType": "external",
    "entrypoint": "cli",
    "cwd": "/repo",
    "gitBranch": "main",
})


def test_queued_prompt_shows() -> None:
    """Show a 2.1.332 queued prompt with `sentAtMs` as a user message."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(QUEUED_PROMPT, 0))

    assert _shown_messages(translation) == [(MessageRole.USER, SHOWN_QUEUED_TEXT)]


def test_mcp_result_shows_browser_step() -> None:
    """Show the browser step from a 2.1.330 MCP tool result with `mcpCallNotReadOnly`."""
    translator = ClaudeCanonicalTranslator()
    translator.translate(_transcript_event(CALL, 0))

    translation = translator.translate(_transcript_event(MCP_RESULT, 1))

    assert [step.payload.action for step in payloads(translation, BrowserInteracted)] == ["Read browser tabs"]


def _shown_messages(translation: TranslationResult) -> list[tuple[MessageRole, object]]:
    return [(created.payload.role, created.payload.content) for created in payloads(translation, MessageCreated)]


def _transcript_event(line: str, position: int) -> RawEvent:
    document: JsonValue = json.loads(line)
    return replace(
        raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=f"claude-{position}"),
        source_position=str(position),
    )
