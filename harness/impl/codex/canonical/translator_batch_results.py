# Copyright (c) 2026 Zhambyl Yermagambet
"""Match explicitly ordered command results to their calls."""

import re

from harness.impl.codex.canonical.item_javascript_calls import JavaScriptToolCall
from harness.impl.codex.canonical.record_actor_records import ToolBatchRecord
from harness.impl.codex.canonical.record_result_documents import CombinedCommandResult
from harness.impl.codex.canonical.record_tool_records import ExecRecord, ExecResultRecord
from harness.impl.codex.ids_session_types import CodexCallId, CodexShellId

type ProcessResult = bool | ExecResultRecord

# The parts of `text(await tools.<name>(<arguments>));` round the name and the
# arguments, which the match compares as they are.
_PRINT_START = re.compile(r"\s*text\s*\(\s*await\s+tools\.")
_ARGUMENTS_START = re.compile(r"\s*\(")
_WHITESPACE = re.compile(r"\s*")
_PRINT_END = re.compile(r"\s*\)\s*\)\s*;?\s*")


def command_result_order(
    call_id: CodexCallId, calls: tuple[JavaScriptToolCall, ...],
) -> tuple[CodexCallId | None, ...]:
    """Keep the result slot for each printed call.

    Returns:
        Call identities, with an empty slot for patch output.

    """
    return tuple(
        None if call.name == "apply_patch" else CodexCallId(f"{call_id}:{index}")
        for index, call in enumerate(calls, start=1)
    )


def ordered_command_results(javascript: str, calls: tuple[JavaScriptToolCall, ...]) -> bool:
    """Check that each command prints its result before the next command.

    The script must be only `text(await tools.<name>(<arguments>));` for
    each call, in order, with optional whitespace. A pattern for each script
    would need a new compile each time, so the match goes part by part.

    Returns:
        True only for direct, sequential command prints.

    """
    position = 0
    for call in calls:
        if call.name not in {"exec_command", "write_stdin", "apply_patch"}:
            return False
        position = _print_end(javascript, position, call)
        if position < 0:
            return False
    return position == len(javascript)


def _print_end(javascript: str, position: int, java_script_tool_call: JavaScriptToolCall) -> int:
    """Match one printed call at a position.

    Returns:
        The position after the call, or -1 if the call is not there.

    """
    start = _PRINT_START.match(javascript, position)
    if start is None or not javascript.startswith(java_script_tool_call.name, start.end()):
        return -1
    arguments_start = _ARGUMENTS_START.match(javascript, start.end() + len(java_script_tool_call.name))
    if arguments_start is None:
        return -1
    arguments_end = _arguments_end(javascript, arguments_start.end(), java_script_tool_call.arguments)
    if arguments_end < 0:
        return -1
    end = _PRINT_END.match(javascript, arguments_end)
    return -1 if end is None else end.end()


def _arguments_end(javascript: str, position: int, arguments: str) -> int:
    """Match optional whitespace and then the arguments as they are.

    Arguments with a character that is not whitespace must start where the
    whitespace before that character starts. Arguments of only whitespace must
    be in the whitespace.

    Returns:
        The position after the arguments, or -1 if they are not there.

    """
    whitespace = _WHITESPACE.match(javascript, position)
    leading_whitespace = _WHITESPACE.match(arguments)
    if whitespace is None or leading_whitespace is None:
        return -1
    if leading_whitespace.end() == len(arguments):
        found = javascript.find(arguments, position, whitespace.end())
        return found if found < 0 else found + len(arguments)
    arguments_start = whitespace.end() - leading_whitespace.end()
    if arguments_start < position or not javascript.startswith(arguments, arguments_start):
        return -1
    return arguments_start + len(arguments)


def command_results(
    tool_batch_record: ToolBatchRecord, exec_result_record: ExecResultRecord,
) -> tuple[ExecResultRecord, ...]:
    """Read one result per direct, sequential command print.

    Returns:
        Matched results, or no results if the output order is not known.

    """
    if not tool_batch_record.ordered_results:
        return ()
    lines = exec_result_record.output.splitlines()
    result_order = tool_batch_record.result_order or tuple(action.call_id for action in tool_batch_record.actions)
    if len(lines) != len(result_order):
        return ()
    matched: list[ExecResultRecord] = []
    for call_id, line in zip(result_order, lines, strict=True):
        if call_id is None:
            continue
        try:
            matched.append(_command_result(call_id, line, exec_result_record.ts))
        except ValueError:
            return ()
    return tuple(matched)


def _command_result(call_id: CodexCallId, line: str, timestamp: str | None) -> ExecResultRecord:
    command = CombinedCommandResult.model_validate_json(line)
    if all(
        field is None for field in (command.output, command.session_id, command.exit_code)
    ):
        msg = "Printed output is not a command result"
        raise ValueError(msg)
    return ExecResultRecord(
        call_id=call_id,
        exit=command.exit_code,
        output=command.output or "",
        process_id=None if command.session_id is None else CodexShellId(str(command.session_id)),
        running=command.session_id is not None and command.exit_code is None,
        ts=timestamp,
    )


def process_call(
    tool_batch_record: ToolBatchRecord, process_result: ProcessResult, process_id: CodexShellId,
) -> ExecRecord | None:
    """Find the command that opened a recorded process.

    Returns:
        The command, or None if the result cannot identify it.

    """
    if isinstance(process_result, bool):
        return None
    matched = command_results(tool_batch_record, process_result)
    if not matched:
        return None
    for action, result in zip(tool_batch_record.actions, matched, strict=True):
        if isinstance(action, ExecRecord) and result.running and result.process_id == process_id:
            return action
    return None
