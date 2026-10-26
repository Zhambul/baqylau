# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the background task notice that Claude Code writes only into the transcript.

Since 2.1.299, Claude Code marks with `queueTranscriptOnly` a task notice that
it does not send to the model: at a usage limit, or after a restart for a
shell of the earlier process. The strict user record model refused the key,
so the background work never finished (live: 6 records in 1 session). The
notice must also open no turn, because no answer comes to end it.
"""

import json
from dataclasses import replace

from domain.event_actor import ActorAssignmentFinished
from domain.event_conversation import TurnStarted
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

CALL_ID = "toolu_01PKKVdgtMrL8s3gdwAQpaNY"
# The keys of a live Claude Code 2.1.309 record, with a short summary.
NOTICE = json.dumps({
    "type": "user",
    "uuid": "notice-record",
    "timestamp": "2026-10-23T02:05:44.006Z",
    "promptSource": "system",
    "origin": {"kind": "task-notification"},
    "queueSkipAttachments": True,
    "queueTranscriptOnly": True,
    "message": {
        "role": "user",
        "content": (
            "<task-notification>\n<task-id>bi6fmukpv</task-id>\n"
            f"<tool-use-id>{CALL_ID}</tool-use-id>\n<status>stopped</status>\n"
            "<summary>Background shell command didn't finish before the previous session ended</summary>\n"
            "</task-notification>"
        ),
    },
})


def test_transcript_only_notice_finishes_work() -> None:
    """Finish the background work of a notice that the model does not get."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(NOTICE))

    assignments = [finished.payload.assignment_id for finished in payloads(translation, ActorAssignmentFinished)]
    assert assignments == [CALL_ID]


def test_transcript_only_notice_opens_no_turn() -> None:
    """Open no turn for a notice that the model does not answer."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(NOTICE))

    assert not payloads(translation, TurnStarted)


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
