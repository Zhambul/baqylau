# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.327 stop hook summary that the strict model refused.

Claude Code 2.1.327 adds `failedHookErrorIndexes` to each `stop_hook_summary`
record. The key gives the positions in `hookErrors` of the errors that come
from a hook that failed. The strict system record model refused the key, so
each stop hook summary was a failed translation (e2e, 2026-11-18: 145 records,
88 scenarios), and the close control failed with a 500 answer when it read
such a record. The dashboard shows nothing for a stop hook summary, so nothing
reads the new key.
"""

import json
from dataclasses import replace

from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_transcript_entries import SystemRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

# The keys of a live Claude Code 2.1.327 stop hook summary, with a short hook
# command and a short folder.
STOP_HOOK_SUMMARY = """
{"parentUuid": "ebba7c2f-707f-4813-92f7-27fe2eed0200", "isSidechain": false, "type": "system",
 "subtype": "stop_hook_summary", "hookCount": 1,
 "hookInfos": [{"command": "python client/claude_hook.py", "durationMs": 45}],
 "hookErrors": [], "failedHookErrorIndexes": [], "hookAdditionalContext": [],
 "preventedContinuation": false, "stopReason": "", "hasOutput": true, "level": "suggestion",
 "timestamp": "2026-11-18T07:08:51.577Z", "uuid": "dcd26674-9fe3-4f87-ac52-9fdae90e6083",
 "toolUseID": "cf3e067e-6d92-4919-b07f-06ad613a426a",
 "session_id": "c2a6178e-e8d4-41bb-b063-d9263e146c2b", "userType": "external", "entrypoint": "cli",
 "cwd": "/tmp/workspace", "sessionId": "c2a6178e-e8d4-41bb-b063-d9263e146c2b",
 "version": "2.1.327", "gitBranch": "main"}
"""


def test_the_stop_hook_summary_keeps_the_key() -> None:
    """Read the empty key of a live Claude Code 2.1.327 stop hook summary."""
    record = SystemRecord.model_validate_json(STOP_HOOK_SUMMARY)

    assert record.failed_hook_error_indexes == ()


def test_the_key_keeps_failed_hook_positions() -> None:
    """Read the positions of a stop hook summary with one failed hook.

    This record is synthetic: the corpus has only an empty list. The Claude Code
    2.1.327 binary writes the key as a list of integers of 0 or more.
    """
    line = json.loads(STOP_HOOK_SUMMARY)
    line |= {"hookErrors": ["hook exited with code 1"], "failedHookErrorIndexes": [0]}

    record = SystemRecord.model_validate(line)

    assert record.failed_hook_error_indexes == (0,)


def test_the_stop_hook_summary_is_plumbing() -> None:
    """Translate a live Claude Code 2.1.327 stop hook summary to no event."""
    result = ClaudeCanonicalTranslator().translate(_transcript_event(STOP_HOOK_SUMMARY))

    assert result.canonical_events == ()
    assert result.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def _transcript_event(line: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0")
    return replace(event, source_position="0")
