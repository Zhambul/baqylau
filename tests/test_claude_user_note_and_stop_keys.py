# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.339 user record keys that the strict model refused.

Claude Code 2.1.339 adds three keys to a user record:

- `brief` on the first prompt of a subagent transcript (e2e: "asked");
- `toolCallEnded` on a refused tool result (e2e: "stopped_during_run", with
  `toolDenialKind: "user-rejected"`; binary: also "stopped_before_run");
- `ownNote` on a meta note that Claude Code wrote itself (e2e: true, with
  `isMeta` and `turnCompanion`).

The strict model refused each key, so each such record was a failed
translation. Nothing reads the keys: a record with a key must give the same
translation as the record without it.
"""

import json
from dataclasses import replace

import pytest

from domain.audit_records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_transcript_entries import UserRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import TranslationResult
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

# The keys of e2e Claude Code 2.1.339 records.
SUBAGENT_PROMPT = r"""
{"parentUuid": null, "isSidechain": true, "promptId": "23f20b3a-f0d0-46b0-b75f-c1a9407ca5c0",
 "agentId": "a4f28f74d684eb07f", "type": "user",
 "message": {"role": "user", "content": "Only say \"Hi\" and nothing more"},
 "rowSource": "recorded", "uuid": "f6c6fa2c-1707-41f4-834a-40a505952145",
 "timestamp": "2026-12-07T21:36:13.305Z", "brief": "asked", "userType": "external", "entrypoint": "cli",
 "cwd": "/repo", "sessionId": "b7f12890-e388-4bb2-812e-9d84c0ff12f4", "version": "2.1.339",
 "gitBranch": "main", "toolLimits": {"tools": ["*"]}}
"""
SUBAGENT_OWN_NOTE = r"""
{"parentUuid": "b08c3c87-b032-4cf8-b9a6-1296e4b5191b", "isSidechain": true,
 "promptId": "f60248e5-d88d-4bbb-ab14-ff8b7a9cf26b", "agentId": "a2a9cd12b546295f5", "type": "user",
 "message": {"role": "user",
   "content": "[Your previous response had no visible output. Please continue and produce a user-visible response.]"},
 "isMeta": true, "turnCompanion": true, "ownNote": true, "uuid": "65ffba8d-d829-46d2-a8d2-cc8e4c1b6497",
 "timestamp": "2026-12-07T21:36:46.344Z", "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "16eb1156-3762-4274-9706-f7f2cf0daad4", "version": "2.1.339", "gitBranch": "main",
 "toolLimits": {"tools": ["*"]}}
"""
REFUSED_TOOL_RESULT = r"""
{"parentUuid": "8aaafbed-3499-4e35-b9fa-9caffc67d282", "isSidechain": false,
 "promptId": "a535eb60-066f-46e0-8ddc-f052fa7e3901", "type": "user",
 "message": {"role": "user", "content": [{"type": "tool_result",
   "content": "The user doesn't want to proceed with this tool use. The tool use was rejected.",
   "is_error": true, "tool_use_id": "toolu_01U3YaFZxStq43h8pkbUXQid"}]},
 "uuid": "5d76d977-648f-481c-a954-cde6b776e9fe", "timestamp": "2026-12-07T21:51:52.615Z",
 "toolUseResult": "User rejected tool use", "toolDenialKind": "user-rejected",
 "toolCallEnded": "stopped_during_run", "sourceToolAssistantUUID": "8aaafbed-3499-4e35-b9fa-9caffc67d282",
 "executedInput": {"sources": ["settings-hook"]}, "session_id": "48159941-ec9b-46a8-a0ea-4667f01fb9d7",
 "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "48159941-ec9b-46a8-a0ea-4667f01fb9d7", "version": "2.1.339", "gitBranch": "main"}
"""

CASES = (
    pytest.param(SUBAGENT_PROMPT, "child_transcript", "brief", id="brief"),
    pytest.param(SUBAGENT_OWN_NOTE, "child_transcript", "ownNote", id="own-note"),
    pytest.param(REFUSED_TOOL_RESULT, "transcript", "toolCallEnded", id="tool-call-ended"),
)


def _translate(line: str, source_type: str, *, without_key: str | None = None) -> TranslationResult:
    record = json.loads(line)
    record.pop(without_key, None)
    event = replace(
        raw_event(record, harness=CLAUDE_CODE_HARNESS, source_type=source_type, raw_event_id="r0"),
        source_position="0",
    )
    return ClaudeCanonicalTranslator().translate(event)


@pytest.mark.parametrize(("line", "source_type", "key"), CASES)
def test_a_new_key_changes_no_fact(
    line: str,
    source_type: str,
    key: str,
) -> None:
    """Translate a 2.1.339 user record, and get the facts of the record without the key."""
    translation = _translate(line, source_type)

    assert translation.decision is not RecordedTranslationDecision.TRANSLATION_FAILED
    assert translation == _translate(line, source_type, without_key=key)


def test_the_new_keys_keep_their_values() -> None:
    """Validate the value of each new key."""
    assert UserRecord.model_validate_json(SUBAGENT_PROMPT).brief == "asked"
    assert UserRecord.model_validate_json(SUBAGENT_OWN_NOTE).own_note is True
    assert UserRecord.model_validate_json(REFUSED_TOOL_RESULT).tool_call_ended == "stopped_during_run"
