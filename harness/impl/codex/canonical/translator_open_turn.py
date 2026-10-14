# Copyright (c) 2026 Zhambyl Yermagambet
"""Find a Codex turn that the earlier part of a rollout leaves open."""

from __future__ import annotations

import dataclasses

from harness.impl.codex.canonical import (
    record_task_records as tasks,
    record_terminal_records,
    record_tool_records as tools,
    rollout,
    rollout_subagent_body,
    rollout_subagent_metadata,
)
from harness.impl.codex.canonical.translator_recovery import backward_lines
from harness.impl.codex.canonical.translator_tool_paths import source_position
from harness.impl.codex.ids_conversation_types import CodexTurnId

# Only these lines can change the result, so the scan parses no other line.
_RECORD_MARKERS = (b'"call_id"', b'"task_started"', b'"task_complete"', b'"turn_aborted"')


@dataclasses.dataclass(frozen=True)
class OpenTurn:
    """Hold a turn that has a start and no end, and its calls with no result."""

    turn: CodexTurnId
    calls: tuple[tools.ExecRecord, ...]


def open_turn_before(source_path: str, raw_position: str) -> OpenTurn | None:
    """Find the turn that is open before a line of a rollout.

    The scan stops at the nearest turn start or turn end. A call with a
    result has finished, or it runs in the background, so it does not come
    with the turn. A child rollout starts with a copy of its parent's
    history, and a turn start in that copy is not a turn of the child.

    Returns:
        The open turn, or None when the nearest turn has an end.

    """
    end_position = source_position(raw_position)
    if end_position is None:
        return None
    scan = _OpenTurnScan(source_path)
    for line in backward_lines(source_path, end_position):
        if scan.ends_at(_turn_record(line)):
            return scan.open_turn
    return None


@dataclasses.dataclass
class _OpenTurnScan:
    source_path: str
    answered: set[str] = dataclasses.field(default_factory=set)
    calls: list[tools.ExecRecord] = dataclasses.field(default_factory=list)
    open_turn: OpenTurn | None = None

    def ends_at(self, record: record_terminal_records.RolloutRecord | None) -> bool:
        if isinstance(record, tools.ExecResultRecord):
            self.answered.add(record.call_id)
        elif isinstance(record, tools.ExecRecord):
            if record.call_id not in self.answered:
                self.calls.append(record)
        elif isinstance(record, tasks.TaskStartedRecord):
            self.open_turn = _child_owned_turn(self.source_path, record, self.calls)
            return True
        return isinstance(record, (tasks.TaskCompleteRecord, tasks.TurnAbortedRecord))


def _turn_record(line: bytes) -> record_terminal_records.RolloutRecord | None:
    if not any(marker in line for marker in _RECORD_MARKERS):
        return None
    try:
        return rollout.parse_line(line.decode())
    except (UnicodeDecodeError, ValueError):
        return None


def _child_owned_turn(
    source_path: str, started: tasks.TaskStartedRecord, calls: list[tools.ExecRecord],
) -> OpenTurn | None:
    if not started.turn:
        return None
    fork_epoch = rollout_subagent_metadata.subagent_fork_epoch(source_path)
    if fork_epoch is not None and not rollout_subagent_body.is_child_bootstrap(started, fork_epoch):
        return None
    turn = CodexTurnId(started.turn)
    # An older record names no turn, but each call after the start is in it.
    in_turn = (dataclasses.replace(call, turn=call.turn or turn) for call in calls)
    return OpenTurn(turn, tuple(in_turn))
