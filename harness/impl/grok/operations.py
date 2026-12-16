# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate Grok tool operations."""

from pathlib import Path

from domain import event_shell, ids
from domain.content import TextContent
from domain.event_base import EventPayload
from domain.outcomes import ExecutionMode, Outcome
from harness.impl.grok import background, files, resources
from harness.impl.grok.records import Activity, ToolResult


def payloads(activity: Activity) -> tuple[EventPayload, ...]:
    """Read one tool call or result.

    Returns:
        The work that the tool performed.

    """
    arguments = activity.tool_input
    if arguments is None or activity.hook_event_name not in {"PreToolUse", "PostToolUse", "PostToolUseFailure"}:
        return ()
    start = activity.hook_event_name == "PreToolUse"
    outcome = Outcome.FAILED if activity.hook_event_name == "PostToolUseFailure" else Outcome.SUCCEEDED
    if activity.tool_name == "AwaitShell" and activity.tool_use_id:
        return (event_shell.ShellWaitChanged(activity.tool_use_id, waiting=start),)
    if activity.tool_name in {"run_terminal_command", "Bash", "Shell"} and activity.tool_use_id:
        return _shell(activity, activity.tool_use_id, outcome)
    if arguments.path:
        path = str(Path(activity.cwd) / arguments.path)
        skill = files.skill(activity, path, outcome)
        return skill if start or skill else files.payloads(activity, path, outcome)
    return () if start else resources.web(activity, outcome)


def _shell(activity: Activity, shell_id: ids.ShellId, outcome: Outcome) -> tuple[EventPayload, ...]:
    if activity.hook_event_name != "PreToolUse":
        return background.started(activity, shell_id) or (_result(activity, shell_id, outcome),)
    if not activity.tool_input or not activity.tool_input.command:
        return ()
    command = TextContent(activity.tool_input.command)
    return (event_shell.ShellStarted(shell_id, command, ExecutionMode.FOREGROUND, None),)


def _shell_output(activity: Activity) -> tuple[int | None, str | None]:
    result = activity.tool_response
    if not isinstance(result, ToolResult):
        return None, result
    output = result.output
    if isinstance(output, list):
        output = bytes(output).decode(errors="replace")
    return result.exit_code, output


def _result(activity: Activity, shell_id: ids.ShellId, outcome: Outcome) -> event_shell.ShellFinished:
    try:
        exit_code, output = _shell_output(activity)
    except ValueError:
        exit_code, output = None, None
    if exit_code:
        outcome = Outcome.FAILED
    text = output or activity.error
    return event_shell.ShellFinished(shell_id, outcome, TextContent(text) if text else None, exit_code)
