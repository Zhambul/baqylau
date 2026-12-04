# Copyright (c) 2026 Zhambyl Yermagambet
"""Parse task notifications from Claude transcripts."""

import html
import re

from harness.impl.claude_code.canonical.transcript_model_activity import (
    BackgroundCommandCompletedTranscriptRecord,
)
from harness.impl.claude_code.canonical.transcript_model_notifications import (
    ActorAssignmentFinishedTranscriptRecord,
    MonitorEndedTranscriptRecord,
    MonitorEventTranscriptRecord,
    TranscriptRecord,
)
from harness.impl.claude_code.ids import ClaudeCodeActorId, ClaudeCodeCallId, ClaudeCodeShellId

TASK_NOTIFICATION = re.compile(r"<task-notification>(.*?)</task-notification>", re.DOTALL)
BACKGROUND_SUMMARY_PREFIX = "Background command"
MONITOR_SUMMARY_PREFIX = "Monitor"
MONITOR_EVENT_SUMMARY_PREFIX = "Monitor event:"
MONITOR_EXPIRED_MARKER = "[Monitor expired"
COMPLETED_STATUS = "completed"
TASK_ID_TAG = "task-id"
TOOL_USE_ID_TAG = "tool-use-id"
# When a Claude Code process exits, the next process writes one note for the
# background tasks that have no end record: "4 background shell command tasks
# didn't finish before the previous session ended". The note has a task ID for
# each task (20 at most), a marker task ID, for example
# "__orphan_summary__:shell" or "__orphan_summary_live__:<task ID>", and the
# status "stopped" or "failed". It has no tool call ID. A task in the note can
# also have its own end notification, but this is not always true. baqylau
# does not end a task from this note: the exit of the earlier process ended
# the session, and a session end already ends each running shell and
# assignment (`actor_end.ended_with_session`).
ORPHAN_SUMMARY_TASK = re.compile(rf"<{TASK_ID_TAG}>\s*__orphan_summary")
# When a subagent ends its turn while its own background work runs, Claude Code
# sends an interim notice with the status "completed" and this summary end. The
# subagent continues when that work ends, and the same task ID then sends the
# final notice with the final result. The interim notice does not end the
# assignment: the lead must wait for the background work, and the store keeps
# the first result of an assignment.
INTERIM_SUMMARY_END = "is waiting on its own background work"


def note_tag(document: str, name: str) -> str | None:
    """Return one tag value from a notification.

    Returns:
        The tag value, if it exists.

    """
    tag_match = re.search(rf"<{name}>(.*?)</{name}>", document, re.DOTALL)
    return tag_match.group(1).strip() if tag_match else None


def task_notification(content: str) -> TranscriptRecord | None:
    """Return the fact in one task notification.

    A notification that names no task and no tool call, such as a goal
    check-in, names no work, so it has no fact. The note of orphaned tasks
    names many tasks and no tool call, so it also names no one work. The
    interim notice of a subagent does not end its work, so it has no fact.

    Returns:
        The parsed transcript record, or None when the notification names no work.

    """
    notification_match = TASK_NOTIFICATION.search(content)
    document = notification_match.group(1) if notification_match else content
    summary = note_tag(document, "summary") or ""
    if summary.startswith(BACKGROUND_SUMMARY_PREFIX):
        return background_notification(document)
    if _monitor_ended(summary, document):
        return monitor_ended_notification(document)
    event = note_tag(document, "event")
    if event is not None:
        return monitor_notification(document, summary, event)
    names_no_work = ORPHAN_SUMMARY_TASK.search(document) is not None or (
        note_tag(document, TASK_ID_TAG) is None and note_tag(document, TOOL_USE_ID_TAG) is None
    )
    if names_no_work or summary.endswith(INTERIM_SUMMARY_END):
        return None
    return assignment_notification(document, summary)


def _monitor_ended(summary: str, document: str) -> bool:
    """Return whether a task notification ends a monitor.

    A monitor's own end arrives in two shapes: a `Monitor "..." stream ended`
        summary, which may also carry the last event, and an expiry notice whose
        event text says the monitor expired. Only a `Monitor event:` summary is
        a progress event.

    Returns:
        Whether the notification ends a monitor.

    """
    if not summary.startswith(MONITOR_SUMMARY_PREFIX):
        return False
    if summary.startswith(MONITOR_EVENT_SUMMARY_PREFIX):
        return MONITOR_EXPIRED_MARKER in (note_tag(document, "event") or "")
    return True


def background_notification(document: str) -> BackgroundCommandCompletedTranscriptRecord:
    """Return a background-command completion.

    Returns:
        The parsed completion.

    """
    return BackgroundCommandCompletedTranscriptRecord(
        ClaudeCodeCallId(note_tag(document, TOOL_USE_ID_TAG) or ""),
        note_tag(document, "status") or COMPLETED_STATUS,
        note_tag(document, "output-file"),
    )


def monitor_notification(document: str, summary: str, event: str) -> MonitorEventTranscriptRecord:
    """Return a monitor event.

    Returns:
        The parsed monitor event.

    """
    return MonitorEventTranscriptRecord(
        ClaudeCodeShellId(note_tag(document, TASK_ID_TAG) or ""),
        summary,
        event,
    )


def monitor_ended_notification(document: str) -> MonitorEndedTranscriptRecord:
    """Return a monitor completion.

    Returns:
        The parsed monitor completion.

    """
    expired = (note_tag(document, "summary") or "").startswith(MONITOR_EVENT_SUMMARY_PREFIX)
    return MonitorEndedTranscriptRecord(
        ClaudeCodeShellId(note_tag(document, TASK_ID_TAG) or ""),
        ClaudeCodeCallId(note_tag(document, TOOL_USE_ID_TAG) or ""),
        note_tag(document, "status") or COMPLETED_STATUS,
        None if expired else note_tag(document, "event"),
    )


def assignment_notification(document: str, summary: str) -> ActorAssignmentFinishedTranscriptRecord:
    """Return an actor-assignment completion.

    Returns:
        The parsed assignment completion.

    """
    actor_id = note_tag(document, TASK_ID_TAG)
    return ActorAssignmentFinishedTranscriptRecord(
        ClaudeCodeCallId(note_tag(document, TOOL_USE_ID_TAG) or ""),
        ClaudeCodeActorId(actor_id) if actor_id else None,
        note_tag(document, "status") or COMPLETED_STATUS,
        summary,
        html.unescape(note_tag(document, "result") or "") or None,
    )
