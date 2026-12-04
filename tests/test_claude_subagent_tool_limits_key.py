# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.337 subagent key that the strict models refused.

Claude Code 2.1.337 adds `toolLimits` to each record of a subagent transcript
(e2e: {"tools": ["*"]}, on user, assistant and attachment records; binary:
`tools` and `disallowedTools`, on each record with an agent id). The strict
models refused the key, so each subagent record was a failed translation.
"""

import json
from dataclasses import replace

import pytest

from domain.audit_records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_common import ToolLimits
from harness.impl.claude_code.canonical.record_transcript_entries import SystemRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

# The keys of e2e Claude Code 2.1.337 subagent records.
USER = r"""
{"parentUuid": null, "isSidechain": true, "promptId": "89fe68a0-4483-47f1-8140-119e6d70bb79",
 "agentId": "ab43c8ca61f23c1ba", "type": "user",
 "message": {"role": "user", "content": "Reply with exactly this one word: first"},
 "rowSource": "recorded", "uuid": "8434c2ed-722c-4e66-a4ae-330f08a6d5bb",
 "timestamp": "2026-12-04T20:08:36.131Z", "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "6a32aa83-0bc0-4f69-b903-ff9d6ca4cd61", "version": "2.1.337", "gitBranch": "main",
 "toolLimits": {"tools": ["*"]}}
"""
ATTACHMENT = r"""
{"parentUuid": "eef1d9b5-e557-4c03-95db-a2ca39eedb95", "isSidechain": true, "agentId": "ab43c8ca61f23c1ba",
 "attachment": {"type": "model", "identity": {"modelId": "claude-haiku-5-5", "marketingName": "Haiku 5.5",
   "knowledgeCutoff": "June 2026"}, "text": "You are powered by the model named Haiku 5.5."},
 "type": "attachment", "uuid": "1acfbba6-66fb-4883-8572-6b67affce312", "timestamp": "2026-12-04T20:08:36.200Z",
 "rendered": [{"content": "<system-reminder>\nYou are powered by the model named Haiku 5.5.\n</system-reminder>"}],
 "renderedRole": "system", "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "6a32aa83-0bc0-4f69-b903-ff9d6ca4cd61", "version": "2.1.337", "gitBranch": "main",
 "toolLimits": {"tools": ["*"]}}
"""
ASSISTANT = r"""
{"parentUuid": "2476bda6-1b40-4360-82f1-37c7363f47d5", "isSidechain": true, "agentId": "ab43c8ca61f23c1ba",
 "message": {"model": "claude-haiku-5-5", "id": "msg_011ChhHpHX4jYVpbiZHWzf8M", "type": "message",
   "role": "assistant", "content": [{"type": "text", "text": "first"}], "stop_reason": "end_turn"},
 "apiBlockIndex": 0, "requestId": "req_011ChhHpGTpLiT3DbSn1XXC9", "requestedModel": "claude-haiku-5-5",
 "promptCacheRequested": "5m", "type": "assistant", "uuid": "50b0a81b-f3a1-43b8-9db5-6b052ad72c78",
 "timestamp": "2026-12-04T20:08:37.638Z", "effort": "low", "madeBy": "model",
 "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "6a32aa83-0bc0-4f69-b903-ff9d6ca4cd61", "version": "2.1.337", "gitBranch": "main",
 "toolLimits": {"tools": ["*"]}}
"""
# No e2e record had a system record of a subagent yet. The binary writes the
# key on each record with an agent id, also with `disallowedTools`.
SYSTEM = r"""
{"parentUuid": "50b0a81b-f3a1-43b8-9db5-6b052ad72c78", "isSidechain": true, "agentId": "ab43c8ca61f23c1ba",
 "type": "system", "subtype": "informational", "content": "A notice.", "level": "info",
 "uuid": "9a1c2d3e-0000-4000-8000-000000000001", "timestamp": "2026-12-04T20:08:38.000Z",
 "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "6a32aa83-0bc0-4f69-b903-ff9d6ca4cd61", "version": "2.1.337", "gitBranch": "main",
 "toolLimits": {"tools": ["Read", "Grep"], "disallowedTools": ["Bash"]}}
"""


@pytest.mark.parametrize("record", [USER, ATTACHMENT, ASSISTANT], ids=["user", "attachment", "assistant"])
def test_a_subagent_record_with_tool_limits(record: str) -> None:
    """Translate a 2.1.337 subagent record with `toolLimits`."""
    event = replace(
        raw_event(json.loads(record), harness=CLAUDE_CODE_HARNESS, source_type="child_transcript", raw_event_id="c0"),
        source_position="0",
    )

    translation = ClaudeCanonicalTranslator().translate(event)

    assert translation.decision is not RecordedTranslationDecision.TRANSLATION_FAILED


def test_a_system_record_with_tool_limits() -> None:
    """Validate a subagent system record with both lists of `toolLimits`."""
    parsed = SystemRecord.model_validate_json(SYSTEM)

    assert parsed.tool_limits == ToolLimits(tools=["Read", "Grep"], disallowed_tools=["Bash"])
