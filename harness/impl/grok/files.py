# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate native Grok file operations."""

import difflib
from pathlib import Path

from domain import event_resource, ids
from domain.content import TextContent
from domain.event_base import EventPayload
from domain.outcomes import FileAction, Outcome
from harness.impl.grok.records import Activity, ToolResult


def payloads(activity: Activity, path: str, outcome: Outcome) -> tuple[event_resource.FileAccessed, ...]:
    """Use the file content from the tool event, even after a later edit.

    Returns:
        One completed file operation for a supported tool.

    """
    if activity.tool_name in {"ReadFile", "read_file", "Read"}:
        response = activity.tool_response
        success = response.success if isinstance(response, ToolResult) else None
        content = TextContent(success.content) if success and success.content is not None else None
        return (event_resource.FileAccessed(path, FileAction.READ, outcome, content=content),)
    if activity.tool_name in {"write", "search_replace", "WriteFile", "write_file", "Edit", "StrReplace", "Write"}:
        return (_change(activity, path, outcome),)
    return ()


def _change(activity: Activity, path: str, outcome: Outcome) -> event_resource.FileAccessed:
    response = activity.tool_response
    arguments = response.edits if isinstance(response, ToolResult) else None
    arguments = arguments or activity.tool_input
    if arguments is None or outcome != Outcome.SUCCEEDED:
        return event_resource.FileAccessed(path, FileAction.UPDATED, outcome)
    old = arguments.old_string or ""
    new = arguments.content or "" if arguments.new_string is None else arguments.new_string
    action = FileAction.UPDATED
    if activity.tool_name in {"write", "Write", "WriteFile", "write_file"} and not old:
        action = FileAction.CREATED
    return _diff(path, action, old, new)


def _diff(path: str, action: FileAction, old: str, new: str) -> event_resource.FileAccessed:
    before = old.splitlines()
    diff = difflib.unified_diff(before, new.splitlines(), path, path, lineterm="")
    lines = tuple(diff)
    return event_resource.FileAccessed(
        path,
        action,
        Outcome.SUCCEEDED,
        lines_added=sum(line.startswith("+") for line in lines[2:]),
        lines_removed=sum(line.startswith("-") for line in lines[2:]),
        unified_diff="\n".join(lines),
        content=TextContent(new),
    )


def skill(activity: Activity, path: str, outcome: Outcome) -> tuple[EventPayload, ...]:
    """Report a skill when Grok reads the instructions from a skills directory.

    Returns:
        The skill event and any file event.

    """
    source = Path(path)
    if not activity.tool_use_id or activity.tool_name not in {"Read", "ReadFile", "read_file"}:
        return ()
    if source.name != "SKILL.md" or source.parent.parent.name != "skills":
        return ()
    key = ids.SkillId(activity.tool_use_id)
    if activity.hook_event_name == "PreToolUse":
        return (event_resource.SkillStarted(key, source.parent.name, None),)
    reads = payloads(activity, path, outcome)
    result = reads[0].content if reads else None
    return (*reads, event_resource.SkillFinished(key, outcome, result))
