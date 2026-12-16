# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep a copy of the own output of each captured call of one foreground command.

shell_calls.py finds the calls and call_wraps.py wraps them. Each copy is next
to the copy of the shell's output, and its location names the call's offset,
so its chunks become `shell.call_progressed` facts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from domain import event_shell, work_state
from harness.impl.claude_code import call_copy_paths, call_wraps, ids as claude_ids, shell_calls

if TYPE_CHECKING:
    from domain.ids import ShellId
    from harness.models.hooks import ShellCapture

CHUNK_SOURCE_TYPE = "foreground_output"
PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
COPY_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_APPEND


@dataclass(frozen=True)
class CopiedCalls:
    """The command with its captured calls wrapped, and the location of each call's copy."""

    command: str
    locations: tuple[event_shell.ShellOutputLocated, ...]


def create_copy(path: str) -> None:
    """Make an empty private copy file and its folders, for a `tee -a` that writes to it."""
    Path(path).parent.mkdir(mode=PRIVATE_DIRECTORY_MODE, exist_ok=True, parents=True)
    os.close(os.open(path, COPY_FLAGS, PRIVATE_FILE_MODE))


def copied_calls(
    command: str, captures: tuple[ShellCapture, ...], shell_copy: str, shell_id: ShellId,
) -> CopiedCalls:
    """Wrap each captured call of the command in a copy of its own output, and make the copy files.

    Returns:
        The wrapped command and the locations; the command unchanged and none when it has no captured call.

    """
    wraps = tuple(
        call_wraps.CallWrap(call, call_copy_paths.call_copy_path(shell_copy, call.offset))
        for call in shell_calls.captured_calls(command, captures)
    )
    for call_wrap in wraps:
        create_copy(call_wrap.path)
    locations = tuple(_located(shell_id, located) for located in wraps)
    return CopiedCalls(call_wraps.wrapped(command, wraps), locations)


def _located(shell_id: ShellId, call_wrap: call_wraps.CallWrap) -> event_shell.ShellOutputLocated:
    return event_shell.ShellOutputLocated(
        shell_id=claude_ids.shell_id_from_claude_code(claude_ids.ClaudeCodeShellId(shell_id)),
        source_path=call_wrap.path,
        chunk_source_type=CHUNK_SOURCE_TYPE,
        delete_source=True,
        initial_size=0,
        initial_modified_at=0,
        wait_for_source_change=False,
        until=work_state.ShellFollowUntil.SHELL_FINISHED,
        call_offset=call_wrap.captured_call.offset,
    )
