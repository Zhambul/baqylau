# Copyright (c) 2026 Zhambyl Yermagambet
"""Do not end an assignment from the interim notice of a waiting subagent.

When a subagent ends its turn while its own background job runs, Claude Code
sends a task notice with the status "completed" and the summary "... is waiting
on its own background work". The subagent continues when the job ends, and the
same task ID then sends the final notice. The translator ended the assignment
from the interim notice. So the lead showed as waiting for a person while the
subagent worked, and the interim reply became the assignment result (live,
2026-12-04, session c13b5736; e2e, 2026-12-04, Claude Code 2.1.336).
"""

import json
from dataclasses import replace

from domain.content import MediaType, TextContent
from domain.event_actor import ActorAssignmentFinished
from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.transcript_parser import parse_line
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

SESSION = "ddd6b77b-33ce-407c-b51c-98f9f01f5256"
TOOL_USE = "toolu_01LWttYE34cFaEU2rmdpW4kb"
# The e2e interim notice of Claude Code 2.1.336, with a short output file.
INTERIM_NOTICE = (
    f"<task-notification>\n<task-id>acd17d999e55b1eb0</task-id>\n<tool-use-id>{TOOL_USE}</tool-use-id>\n"
    "<output-file>/tmp/tasks/acd17d999e55b1eb0.output</output-file>\n<status>completed</status>\n"
    '<summary>Agent "e2e_child_waits" is waiting on its own background work</summary>\n'
    "<note>This agent stopped with background work of its own still running. It may resume on its own "
    "when that work completes or reports, and the same task-id notifies again if it does; the result "
    "below may be interim.</note>\n<result>WAITING</result>\n<usage><subagent_tokens>14892</subagent_tokens>"
    "<tool_uses>1</tool_uses><duration_ms>2689</duration_ms></usage>\n</task-notification>"
)
# The final notice of the same task. Its summary is the live summary shape.
FINAL_NOTICE = (
    INTERIM_NOTICE
    .replace("is waiting on its own background work", "finished")
    .replace(
        "<note>This agent stopped with background work of its own still running. It may resume on its own "
        "when that work completes or reports, and the same task-id notifies again if it does; the result "
        "below may be interim.</note>\n",
        "",
    )
    .replace("WAITING", "CHILD_WAIT_DONE")
)


def test_a_queued_interim_notice_has_no_fact() -> None:
    """Give no record for the queued copy of the interim notice."""
    assert parse_line(_queued(INTERIM_NOTICE)) is None


def test_a_delivered_interim_notice_has_no_fact() -> None:
    """Translate the delivered interim notice to no event."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(_delivered(INTERIM_NOTICE)))

    assert translation.canonical_events == ()
    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def test_a_final_notice_gives_the_final_result() -> None:
    """End the assignment from the final notice, with the final reply."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(_delivered(FINAL_NOTICE)))

    finishes = [
        event.payload for event in translation.canonical_events if isinstance(event.payload, ActorAssignmentFinished)
    ]
    assert [(finish.assignment_id, finish.result) for finish in finishes] == [
        (TOOL_USE, TextContent("CHILD_WAIT_DONE", MediaType.TEXT_MARKDOWN)),
    ]


def _queued(notice: str) -> str:
    return json.dumps({
        "type": "queue-operation",
        "operation": "enqueue",
        "timestamp": "2026-12-04T07:55:50.384Z",
        "sessionId": SESSION,
        "content": notice,
    })


def _delivered(notice: str) -> str:
    # The keys of the e2e delivered notice, with a short folder.
    return json.dumps({
        "parentUuid": "126c99c8-45b2-48b1-8b2c-5fd338a4c24c",
        "isSidechain": False,
        "promptId": "27908e73-d5de-45a3-b620-877869ab99b5",
        "type": "user",
        "message": {"role": "user", "content": notice},
        "uuid": "ae86543f-8c17-4283-adea-79752bb4e7d7",
        "timestamp": "2026-12-04T07:55:50.400Z",
        "permissionMode": "bypassPermissions",
        "origin": {"kind": "task-notification", "producer": "session-task", "runId": "0mx8ovq7u-90be8a2c"},
        "promptSource": "system",
        "sentAtMs": 1796370950384,
        "rowSource": "recorded",
        "turnOrigin": "task_notification",
        "turnPromptId": "27908e73-d5de-45a3-b620-877869ab99b5",
        "turnPosition": {"promptIndex": 1, "turnIndex": 2},
        "queueSkipAttachments": True,
        "userType": "external",
        "entrypoint": "cli",
        "cwd": "/work/project",
        "sessionId": SESSION,
        "version": "2.1.336",
        "gitBranch": "main",
    })


def _transcript_event(line: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0")
    return replace(event, source_position="0")
