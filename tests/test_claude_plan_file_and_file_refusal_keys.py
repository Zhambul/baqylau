# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.334 records that the strict models refused.

Claude Code 2.1.334 adds `namesPlanFile` to a Write or ExitPlanMode call that
names the plan file of the session (corpus: "in_default_directory"). It adds
`toolResultFileRefusal` to the error result of a file tool (corpus:
{"reason": "file_not_found"}). It also adds `tag` to an informational notice
(live: "auto_compact_window"). The strict models refused the three keys, so
each record was a failed translation, and the failed file read did not show in
the feed (e2e, 2026-12-02: 9 call records and 1 result record; 10 scenarios had
errors. Live: 1 notice in session 02117a54).
"""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain.audit_records import RecordedTranslationDecision
from domain.event_resource import FileAccessed
from domain.outcomes import FileAction, Outcome
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
CONTENT = "content"
CALL_ID = "toolu_01DLTBwcM9CVad7nZqVTLAtV"
CALL_RECORD_ID = "efc7b47f-58cc-4e7f-a016-f72bb398a158"
SESSION_ID = "0fcc582e-334c-4b61-8810-0b7b904af41c"
ERROR_TEXT = "File does not exist. Note: your current working directory is /repo."

type StringKeys = dict[str, str]


# The keys of a live Claude Code 2.1.334 tool call record.
def _call(name: str, tool_input: StringKeys, keys: StringKeys) -> str:
    tool_use = {TYPE: "tool_use", "id": CALL_ID, "name": name, "input": tool_input}
    return json.dumps({
        "parentUuid": "4df8d94a-f0a2-44c2-aefb-b40b7efcd5cc",
        "isSidechain": False,
        "message": {
            "model": "claude-sonnet-5-5",
            "id": "msg_011ChcExfgRsHCQDbQgSBLTv",
            TYPE: "message",
            "role": "assistant",
            CONTENT: [tool_use],
            "stop_reason": "tool_use",
        },
        "toolInputStreamMs": 20,
        **keys,
        "apiBlockIndex": 0,
        "requestId": "req_011ChcFB6mczYJrpRNKpgDDf",
        "requestedModel": "claude-sonnet-5-5",
        TYPE: "assistant",
        "uuid": CALL_RECORD_ID,
        "timestamp": "2026-12-02T04:07:37.000Z",
        "madeBy": "model",
        "sessionId": SESSION_ID,
        "userType": "external",
        "entrypoint": "cli",
        "cwd": "/repo",
        "version": "2.1.334",
        "gitBranch": "main",
    })


# The keys of a live Claude Code 2.1.334 Read error result.
REFUSED_RESULT = json.dumps({
    "parentUuid": CALL_RECORD_ID,
    "isSidechain": False,
    "promptId": "832046bf-96a0-46c1-8b48-2787cd019702",
    TYPE: "user",
    "message": {
        "role": "user",
        CONTENT: [{TYPE: "tool_result", CONTENT: ERROR_TEXT, "is_error": True, "tool_use_id": CALL_ID}],
    },
    "uuid": "2d4b8ff6-2784-4218-8364-79b710c9f6a8",
    "timestamp": "2026-12-02T04:07:37.516Z",
    "toolUseResult": f"Error: {ERROR_TEXT}",
    "toolResultFileRefusal": {"reason": "file_not_found"},
    "sourceToolAssistantUUID": CALL_RECORD_ID,
    "permissionDecision": {"decision": "accept", "source": "config", "reasonType": "mode"},
    "sessionId": SESSION_ID,
    "userType": "external",
    "entrypoint": "cli",
    "cwd": "/repo",
    "version": "2.1.334",
    "gitBranch": "main",
})


@pytest.mark.parametrize("where", ["in_default_directory", "in_project"])
def test_plan_file_call_is_translated(where: str) -> None:
    """Translate a 2.1.334 Write call with `namesPlanFile`."""
    call = _call("Write", {"file_path": "/repo/plan.md", CONTENT: "# Plan"}, {"namesPlanFile": where})

    translation = ClaudeCanonicalTranslator().translate(_transcript_event(call, 0))

    assert translation.decision is RecordedTranslationDecision.TRANSLATED


def test_refused_file_read_keeps_its_path() -> None:
    """Show a failed read from a 2.1.334 Read error result with `toolResultFileRefusal`."""
    translator = ClaudeCanonicalTranslator()
    translator.translate(_transcript_event(_call("Read", {"file_path": "/repo/missing.txt"}, {}), 0))

    translation = translator.translate(_transcript_event(REFUSED_RESULT, 1))

    reads = [read.payload for read in payloads(translation, FileAccessed)]
    assert [(read.path, read.action, read.outcome) for read in reads] == [
        ("/repo/missing.txt", FileAction.READ, Outcome.FAILED),
    ]


# The keys of a live Claude Code 2.1.334 informational notice.
TAGGED_NOTICE = json.dumps({
    "parentUuid": "e37b073f-4155-4242-a27d-5da05e0bf129",
    "isSidechain": False,
    TYPE: "system",
    "subtype": "informational",
    CONTENT: "This session is on auto, which now autocompacts near 400k tokens instead of 1m.",
    "isMeta": False,
    "timestamp": "2026-12-02T04:47:09.337Z",
    "uuid": "1f0551af-171d-4786-99f9-d93f7dfd88c9",
    "level": "notice",
    "tag": "auto_compact_window",
    "sessionId": "02117a54-afe5-487b-ab8d-2f6868111cb7",
    "version": "2.1.334",
})


def test_tagged_notice_is_ignored() -> None:
    """Ignore a 2.1.334 informational notice with `tag`, as other notices."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(TAGGED_NOTICE, 0))

    assert translation.decision is RecordedTranslationDecision.IGNORED_NONSEMANTIC


def _transcript_event(line: str, position: int) -> RawEvent:
    document: JsonValue = json.loads(line)
    return replace(
        raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=f"claude-{position}"),
        source_position=str(position),
    )
