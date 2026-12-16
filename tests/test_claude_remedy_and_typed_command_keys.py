# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a refused tool result with the remedy and typed command keys.

Claude Code 2.1.333 or earlier can add `toolResultRemedy` (how to repair a
refused tool call, for example {"kind": "advice_to_claude"}) and
`toolResultTypedCommand` (the slash command of a Skill call that runs only when
the person types it) to the error result of a tool call. No live record and no
e2e record has them yet, so this record follows the shape that the binary
writes. Without the two fields, the strict user record model refuses the
result, and the skill call does not finish in the feed.
"""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from domain.event_resource import SkillFinished
from domain.outcomes import Outcome
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
CONTENT = "content"
CALL_ID = "toolu_01QfSk1LLtypedCommandXy"
CALL_RECORD_ID = "5c0f6e7a-2b55-4b0e-9a57-0d4f1b2b8e11"
SESSION_ID = "0fcc582e-334c-4b61-8810-0b7b904af41c"
ERROR_TEXT = "commit runs only when the user types it at the prompt."

SKILL_CALL = json.dumps({
    TYPE: "assistant",
    "uuid": CALL_RECORD_ID,
    "timestamp": "2026-12-02T04:07:37.000Z",
    "message": {
        "id": "msg_011ChcExfgRsHCQDbQgSBLTv",
        "role": "assistant",
        CONTENT: [{TYPE: "tool_use", "id": CALL_ID, "name": "Skill", "input": {"skill": "commit"}}],
        "stop_reason": "tool_use",
    },
    "sessionId": SESSION_ID,
})

# The error result that the binary writes for a refused tool call.
REFUSED_RESULT = json.dumps({
    "parentUuid": CALL_RECORD_ID,
    "isSidechain": False,
    TYPE: "user",
    "message": {
        "role": "user",
        CONTENT: [{
            TYPE: "tool_result",
            CONTENT: f"<tool_use_error>{ERROR_TEXT}</tool_use_error>",
            "is_error": True,
            "tool_use_id": CALL_ID,
        }],
    },
    "uuid": "8d2b7f4e-6a0c-4f7e-9d0b-3c6a1e5f2a90",
    "timestamp": "2026-12-02T04:07:38.000Z",
    "toolUseResult": f"Error: {ERROR_TEXT}",
    "toolResultRemedy": {"kind": "advice_to_claude"},
    "toolResultTypedCommand": "commit",
    "sourceToolAssistantUUID": CALL_RECORD_ID,
    "sessionId": SESSION_ID,
    "userType": "external",
    "entrypoint": "cli",
    "cwd": "/repo",
    "version": "2.1.334",
})


def test_refused_skill_result_finishes_skill() -> None:
    """Finish a skill call from an error result with the remedy and typed command keys."""
    translator = ClaudeCanonicalTranslator()
    translator.translate(_transcript_event(SKILL_CALL, 0))

    translation = translator.translate(_transcript_event(REFUSED_RESULT, 1))

    finished = [skill.payload for skill in payloads(translation, SkillFinished)]
    outcomes = [(skill.skill_id, skill.outcome) for skill in finished]
    assert outcomes == [(CALL_ID, Outcome.FAILED)]


def _transcript_event(line: str, position: int) -> RawEvent:
    document: JsonValue = json.loads(line)
    return replace(
        raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=f"claude-{position}"),
        source_position=str(position),
    )
