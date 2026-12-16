# Copyright (c) 2026 Zhambyl Yermagambet
"""Check file, task and plan records from Grok."""

from pathlib import Path

from domain import content, event_resource, event_work, ids, work_state
from harness.impl.grok import gateway, translator
from harness.models import hooks, raw_events


def _result(directory: Path, fields: str) -> raw_events.RawEvent:
    payload = (
        '{"session_id":"00000000-0000-4000-8000-000000000033","timestamp":"2026-12-14T08:30:00Z",'
        '"hook_event_name":"PostToolUse","cwd":"/work","tool_use_id":"call",'
        f'{fields}}}'
    ).encode()
    request = hooks.HarnessHookRequest(payload, None, None, None, None)
    return gateway.GrokHooks(directory).receive_hook(request).raw_events[0]


def test_task_ownership(tmp_path: Path) -> None:
    """Keep distinct task IDs and the order of the native task list."""
    record = _result(
        tmp_path,
        '"tool_name":"todo_write","tool_input":{},"tool_response":{"success":{"todos":['
        '{"id":"a","content":"read","status":"TODO_STATUS_COMPLETED"},'
        '{"id":"b","content":"write","status":"TODO_STATUS_IN_PROGRESS"}]}}',
    )
    first, second, membership = translator.GrokTranslator().translate(record).canonical_events
    assert first.event_id != second.event_id
    actor = record.actor_id
    assert first.payload == event_work.TaskChanged(
        ids.TaskId(f"{actor}:a"), "read", None, work_state.TaskState.COMPLETED, actor,
    )
    assert membership.payload == event_work.TaskListChanged(
        ids.TaskListId(actor),
        (ids.TaskId(f"{actor}:a"), ids.TaskId(f"{actor}:b")),
    )


def test_native_plan(tmp_path: Path) -> None:
    """Use the native tool ID to match the decision."""
    record = _result(
        tmp_path, '"tool_name":"CreatePlan","tool_input":{"plan":"Read file"},"tool_response":{"success":{}}',
    )
    event = translator.GrokTranslator().translate(record).canonical_events[0]
    assert event.payload == event_work.PlanProposed(
        ids.AttentionId("call"), content.TextContent("Read file"),
    )


def test_native_edit(tmp_path: Path) -> None:
    """Rebuild the diff from the recorded edit without opening the file."""
    record = _result(
        tmp_path,
        '"tool_name":"search_replace","tool_input":{"path":"example"},'
        '"tool_response":{"EditsApplied":{"old_string":"one","new_string":"two"}}',
    )
    change = translator.GrokTranslator().translate(record).canonical_events[0].payload
    assert isinstance(change, event_resource.FileAccessed)
    assert change.path == "/work/example"
    assert (change.lines_added, change.lines_removed) == (1, 1)
    assert change.unified_diff and change.unified_diff.endswith("-one\n+two")
