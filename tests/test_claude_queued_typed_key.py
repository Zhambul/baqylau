# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.336 key that the strict model refused.

Claude Code 2.1.336 adds `typed` to the queued command attachment of a prompt
that a person sends while the agent works (corpus: the same text as `prompt`).
The strict model refused the key, so the queued prompt gave no user message
and no turn, and the e2e waited for the prompt until it stopped (e2e,
2026-12-04: three scenarios with a queued prompt).
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from domain.messaging import MessageRole
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

SHOWN_PROMPT = TextContent("Reply only with QUEUED_WORK_DONE.", MediaType.TEXT_PLAIN)
# The keys of an e2e Claude Code 2.1.336 queued prompt, with a short rendered text.
QUEUED_PROMPT = r"""
{"parentUuid": "909904ef-e503-4410-bf95-97d3718f858d", "isSidechain": false,
 "attachment": {"type": "queued_command", "prompt": "Reply only with QUEUED_WORK_DONE.",
   "source_uuid": "744b1747-70b7-4f7a-84a2-bd4ce01b8d96", "delivery_id": "eb7adfdf-d2da-4716-a966-d9476c726a84",
   "commandMode": "prompt", "origin": {"kind": "human"}, "timestamp": "2026-12-03T20:36:29.297Z",
   "typed": "Reply only with QUEUED_WORK_DONE.", "humanTurn": true},
 "type": "attachment", "uuid": "347fc82f-d962-433e-aeb5-d0a9396fc28b", "timestamp": "2026-12-03T20:36:29.297Z",
 "rendered": [{"content": "<system-reminder>\nReply only with QUEUED_WORK_DONE.\n</system-reminder>"}],
 "renderedRole": "system", "session_id": "f55e4303-1854-41fb-a703-2ca2f649efe9", "userType": "external",
 "entrypoint": "cli", "cwd": "/repo", "sessionId": "f55e4303-1854-41fb-a703-2ca2f649efe9",
 "version": "2.1.336", "gitBranch": "main"}
"""


def test_a_typed_queued_prompt_is_shown() -> None:
    """Show a 2.1.336 queued prompt with `typed` as a user message."""
    event = replace(
        raw_event(json.loads(QUEUED_PROMPT), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="c0"),
        source_position="0",
    )
    created = payloads(ClaudeCanonicalTranslator().translate(event), MessageCreated)

    assert [(message.payload.role, message.payload.content) for message in created] == [
        (MessageRole.USER, SHOWN_PROMPT),
    ]
