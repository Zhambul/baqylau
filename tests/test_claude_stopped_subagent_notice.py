# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the queued notice of a stopped subagent that Claude Code 2.1.312 writes.

When Claude Code stops a subagent, 2.1.312 adds `toolsUsedDelta` to the
queued command attachment of its task notice. The strict attachment model
refused the key, so the record was a failed translation (e2e, 2026-10-28: 2
records, in the scenarios that stop or interrupt a subagent).
"""

import json
from dataclasses import replace

from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

# The keys of an e2e Claude Code 2.1.312 record, with a short notice.
NOTICE = json.dumps({
    "type": "attachment",
    "uuid": "notice-record",
    "parentUuid": "parent-record",
    "isSidechain": False,
    "timestamp": "2026-10-28T04:15:09.021Z",
    "attachment": {
        "type": "queued_command",
        "prompt": "<task-notification>\n<task-id>ac460c32</task-id>\n<status>killed</status>\n</task-notification>",
        "source_uuid": "623387af-20ed-4015-8542-622d632150e4",
        "delivery_id": "0c9fddf7-9e5b-498b-95a6-4ac4820f6eb0",
        "commandMode": "task-notification",
        "origin": {"kind": "task-notification", "producer": "session-task"},
        "runId": "0mvrlpcub-b97935de",
        "timestamp": "2026-10-28T04:15:09.021Z",
        "toolsUsedDelta": ["Bash"],
    },
    "rendered": [{"content": "<system-reminder>\n<tools-used-before-summary>Bash</tools-used-before-summary>"}],
})


def test_stopped_subagent_notice_has_no_fact() -> None:
    """Translate the queued notice copy as a record with no fact, as before the new key."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(NOTICE))

    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
