# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.333 tool result records that the strict model refused.

Claude Code 2.1.333 adds `toolResultScreened` to each tool result (corpus:
false). When a PreToolUse hook from the settings changed the tool input, it
also adds `executedInput` (corpus: {"sources": ["settings-hook"]}). The baqylau
hook changes a Bash command so that it copies its output. The strict user record
model refused the two keys, so each tool result was a failed translation, and
the shell never finished in the feed (live, 2026-12-01: session 50a1dfd7).
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import TYPE_CHECKING

import pytest

from domain.event_shell import ShellFinished
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
CALL_ID = "toolu_01CZUMnWjDxCJ8KaPqSXajan"
CALL_RECORD_ID = "0a9cc194-de3f-4fa9-af5b-4e32d1d52565"
CALL = json.dumps({
    TYPE: "assistant",
    "uuid": CALL_RECORD_ID,
    "timestamp": "2026-11-30T22:42:46.000Z",
    "message": {
        "id": "response-one",
        "role": "assistant",
        "content": [{TYPE: "tool_use", "id": CALL_ID, "name": "Bash", "input": {"command": "echo ok"}}],
        "stop_reason": "tool_use",
    },
})
HOOK_DECISION = MappingProxyType({"decision": "accept", "source": "hook", "reasonType": "hook"})
MODE_DECISION = MappingProxyType({"decision": "accept", "source": "config", "reasonType": "mode"})
CHANGED_BY_HOOK = MappingProxyType({
    "permissionDecision": dict(HOOK_DECISION),
    "executedInput": {"sources": ["settings-hook"]},
})
NOT_CHANGED = MappingProxyType({"permissionDecision": dict(MODE_DECISION)})


# The keys of a live Claude Code 2.1.333 tool result, with a short output.
def _result(keys: Mapping[str, object]) -> str:
    return json.dumps({
        "parentUuid": CALL_RECORD_ID,
        "isSidechain": False,
        "promptId": "ce38677a-bb8c-4784-b982-0047a088367e",
        TYPE: "user",
        "message": {
            "role": "user",
            "content": [{"tool_use_id": CALL_ID, TYPE: "tool_result", "content": "ok", "is_error": False}],
        },
        "uuid": "59eb9d0a-eaf6-46dc-b134-7c15610e1134",
        "timestamp": "2026-11-30T22:42:46.465Z",
        "toolUseResult": {
            "stdout": "ok",
            "stderr": "",
            "interrupted": False,
            "isImage": False,
            "noOutputExpected": False,
        },
        "sandboxed": False,
        "sourceToolAssistantUUID": CALL_RECORD_ID,
        "toolResultScreened": False,
        **keys,
        "sessionId": "50a1dfd7-120f-4621-bec7-7da8f5e8b2dc",
        "userType": "external",
        "entrypoint": "cli",
        "cwd": "/repo",
        "version": "2.1.333",
        "gitBranch": "main",
    })


@pytest.mark.parametrize("keys", [CHANGED_BY_HOOK, NOT_CHANGED], ids=["executed-input", "screened-only"])
def test_screened_shell_result_finishes_shell(keys: Mapping[str, object]) -> None:
    """Finish the shell from a 2.1.333 tool result with `toolResultScreened`."""
    translator = ClaudeCanonicalTranslator()
    translator.translate(_transcript_event(CALL, 0))

    translation = translator.translate(_transcript_event(_result(keys), 1))

    assert [finished.payload.shell_id for finished in payloads(translation, ShellFinished)] == [CALL_ID]


def _transcript_event(line: str, position: int) -> RawEvent:
    document: JsonValue = json.loads(line)
    return replace(
        raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=f"claude-{position}"),
        source_position=str(position),
    )
