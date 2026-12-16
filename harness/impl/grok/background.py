# Copyright (c) 2026 Zhambyl Yermagambet
"""Follow native Grok terminal files until a command exits."""

import base64
import re

from pydantic import TypeAdapter

from domain import content, event_shell, ids, outcomes, records, work_state
from domain.event_base import EventPayload
from harness.impl.grok.records import Activity, ToolResult
from harness.models import directives, raw_event_builders as builders, raw_events

SOURCE = "grok_terminal"
FOOTER = re.compile(r"\n---\nexit_code: (-?\d+)\nelapsed_ms: \d+\nended_at: [^\n]+\n---\s*\Z")


def started(activity: Activity, shell_id: ids.ShellId) -> tuple[EventPayload, ...]:
    """Locate a native terminal by its numeric task ID.

    Returns:
        The background transition and a read-only file subscription.

    """
    result = activity.tool_response
    path = activity.transcript_path
    if not isinstance(result, ToolResult) or result.type != "BackgroundTaskStarted":
        return ()
    moved = event_shell.ShellBackgrounded(shell_id)
    if not path or not result.task_id or not result.task_id.isdecimal():
        return (moved,)
    roots = (part.parent for part in path.parents if part.name == "agent-transcripts")
    root = next(roots, None)
    if root is None:
        return (moved,)
    return (
        moved,
        event_shell.ShellOutputLocated(
            shell_id,
            str(root / "terminals" / f"{result.task_id}.txt"),
            SOURCE,
            delete_source=False,
            initial_size=0,
            initial_modified_at=0,
            wait_for_source_change=False,
            until=work_state.ShellFollowUntil.SHELL_FINISHED,
        ),
    )


def translate(raw_event: raw_events.RawEvent) -> raw_events.TranslationResult:
    """Read the command output between the header and the completion record.

    Returns:
        A progress update and, for the last chunk, the exit status.

    """
    chunk = TypeAdapter(directives.ShellOutputChunk).validate_json(raw_event.payload)
    events = tuple(
        builders.canonical_event(
            raw_event,
            builders.CanonicalEventDraft(
                "shell",
                chunk.shell_id,
                f"{type(fact).__name__}:{chunk.ordinal}",
                fact,
            ),
        )
        for fact in _facts(chunk)
    )
    decision = records.RecordedTranslationDecision
    return raw_events.TranslationResult(events, decision.TRANSLATED if events else decision.IGNORED_NONSEMANTIC)


def _facts(chunk: directives.ShellOutputChunk) -> list[EventPayload]:
    text = base64.b64decode(chunk.content_base64, validate=True).decode(errors="replace")
    if not chunk.ordinal and text.startswith("---\n"):
        text = text.partition("\n---\n")[2]
    footer = FOOTER.search(text)
    output = text[: footer.start()] if footer else text
    facts: list[EventPayload] = []
    if output:
        facts.append(
            event_shell.ShellProgressed(
                chunk.shell_id,
                chunk.ordinal,
                chunk.stream,
                content.TextContent(output),
                outcomes.OutputMode.APPEND,
            ),
        )
    if footer:
        facts.extend(_finish(chunk.shell_id, int(footer[1])))
    return facts


def _finish(shell_id: ids.ShellId, code: int) -> tuple[EventPayload, ...]:
    outcome = outcomes.Outcome.FAILED if code else outcomes.Outcome.SUCCEEDED
    return (
        event_shell.ShellFinished(shell_id, outcome, None, code),
        event_shell.ShellOutputFinished(shell_id, outcome),
    )
