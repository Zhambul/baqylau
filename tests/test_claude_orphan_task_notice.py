# Copyright (c) 2026 Zhambyl Yermagambet
"""Give no fact for the Claude Code note of orphaned tasks.

When a Claude Code process exits, the next process writes one task
notification for the background tasks that have no end record. The note has a
task ID for each task, a marker task ID that starts with "__orphan_summary",
and no tool call ID. The parser read only the first task ID, so the note became
an assignment finish with an empty assignment ID. The public API refused that
fact, so the queued note and the delivered note were failed translations
(live, 2026-11-23: 2 records, after a restart of the computer).
"""

import json
from dataclasses import replace

from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.transcript_parser import parse_line
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

SESSION = "688ec210-c603-4ae3-9d97-badaa4982009"
# The live note of four background shell tasks of Claude Code 2.1.330.
SHELL_NOTE = (
    "<task-notification>\n<task-id>b92frhumx</task-id>\n<task-id>bro2g32ek</task-id>\n"
    "<task-id>b8zsa8q9u</task-id>\n<task-id>bwdis870t</task-id>\n"
    "<task-id>__orphan_summary__:shell</task-id>\n<status>stopped</status>\n"
    "<summary>4 background shell command tasks didn't finish before the previous session ended. "
    "Task ids: b92frhumx, bro2g32ek, b8zsa8q9u, bwdis870t.</summary>\n"
    "<note>No completion record was found for them in the previous session. They may have been stopped "
    "(via the UI, Monitor timeout, or agent teardown — these leave no transcript marker), or they may "
    "have been running when the previous Claude Code process exited. They have been marked stopped. "
    'Task ids in this notification beginning with "__orphan_summary" are internal scan markers, '
    "not tasks.</note>\n</task-notification>"
)
QUEUED_NOTE = json.dumps({
    "type": "queue-operation", "operation": "enqueue", "timestamp": "2026-11-23T03:12:28.176Z",
    "sessionId": SESSION, "content": SHELL_NOTE,
})
# The keys of the live delivered note, with a short folder.
DELIVERED_NOTE = json.dumps({
    "parentUuid": "e86da08a-73a1-4ef2-96f7-63a1b340530a", "isSidechain": False,
    "promptId": "f2ef2eda-9707-4229-8580-5151362a57d0", "type": "user",
    "message": {"role": "user", "content": SHELL_NOTE}, "uuid": "1ad65307-0174-4016-bb79-cbbc0378b977",
    "timestamp": "2026-11-23T03:12:28.617Z", "permissionMode": "bypassPermissions",
    "origin": {"kind": "task-notification"}, "promptSource": "system", "queueSkipAttachments": True,
    "queueTranscriptOnly": True, "userType": "external", "entrypoint": "cli", "cwd": "/work/project",
    "sessionId": SESSION, "version": "2.1.330", "gitBranch": "main",
})


def test_a_queued_orphan_note_has_no_fact() -> None:
    """Give no record for the live queued note of four shell tasks."""
    assert parse_line(QUEUED_NOTE) is None


def test_a_delivered_orphan_note_has_no_fact() -> None:
    """Translate the live delivered note of four shell tasks to no event."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(DELIVERED_NOTE))

    assert translation.canonical_events == ()
    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def test_a_failed_agent_orphan_note_has_no_fact() -> None:
    """Give no record for a note of a failed agent task.

    This note is synthetic: the live notes show only shell tasks. The Claude
    Code 2.1.330 binary also writes the note for agent tasks with the status
    "failed", and adds a "__orphan_summary_live__" marker for a task that
    still runs.
    """
    note = (
        "<task-notification>\n<task-id>a1b2c3d4e5f6a7b8c</task-id>\n"
        "<task-id>__orphan_summary__:agent</task-id>\n"
        "<task-id>__orphan_summary_live__:a9f8e7d6c5b4a3b2c</task-id>\n<status>failed</status>\n"
        "<summary>1 background agent tasks didn't finish before the previous session ended. "
        "Task ids: a1b2c3d4e5f6a7b8c.</summary>\n</task-notification>"
    )
    queued = json.loads(QUEUED_NOTE)
    queued["content"] = note

    assert parse_line(json.dumps(queued)) is None


def _transcript_event(line: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0")
    return replace(event, source_position="0")
