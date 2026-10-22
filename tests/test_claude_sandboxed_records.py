# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the tool result record of Claude Code 2.1.307 that the strict model refused.

Claude Code 2.1.307 tells on each tool result whether the sandbox ran the
call. The strict user record model refused the new key, so each shell result
was a failed translation, and the shell never finished in the feed (live,
2026-10-22: 33 records in 3 sessions).
"""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from domain.event_shell import ShellFinished
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
CALL_ID = "toolu_016PsNRf34snWsqbcqnD4TmG"
CALL_RECORD_ID = "call-record"
CALL = json.dumps({
    TYPE: "assistant",
    "uuid": CALL_RECORD_ID,
    "timestamp": "2026-10-22T07:15:15.000Z",
    "message": {
        "id": "response-one",
        "role": "assistant",
        "content": [{TYPE: "tool_use", "id": CALL_ID, "name": "Bash", "input": {"command": "echo ok"}}],
        "stop_reason": "tool_use",
    },
})
# The keys of a live Claude Code 2.1.307 record, with a short output.
RESULT = json.dumps({
    TYPE: "user",
    "uuid": "result-record",
    "timestamp": "2026-10-22T07:15:16.000Z",
    "sourceToolAssistantUUID": CALL_RECORD_ID,
    "permissionDecision": {"decision": "accept", "source": "config", "reasonType": "mode"},
    "sandboxed": False,
    "message": {
        "role": "user",
        "content": [{"tool_use_id": CALL_ID, TYPE: "tool_result", "content": "ok", "is_error": False}],
    },
    "toolUseResult": {"stdout": "ok", "stderr": "", "interrupted": False, "isImage": False, "noOutputExpected": False},
})


def test_sandboxed_shell_result_finishes_shell() -> None:
    """Finish the shell from a tool result that tells whether the sandbox ran it."""
    translator = ClaudeCanonicalTranslator()
    translator.translate(_transcript_event(CALL, 0))

    translation = translator.translate(_transcript_event(RESULT, 1))

    assert [finished.payload.shell_id for finished in payloads(translation, ShellFinished)] == [CALL_ID]


def _transcript_event(line: str, position: int) -> RawEvent:
    document: JsonValue = json.loads(line)
    return replace(
        raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=f"claude-{position}"),
        source_position=str(position),
    )
