# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the Codex turn and plan that the earlier part of a rollout leaves open."""

from __future__ import annotations

import dataclasses

from harness.impl.codex.canonical import (
    record_interaction_records as interactions,
    record_task_records as tasks,
    record_terminal_records,
    record_tool_records as tools,
    rollout,
    rollout_subagent_body,
    rollout_subagent_metadata,
)
from harness.impl.codex.canonical.translator_recovery import backward_lines
from harness.impl.codex.canonical.translator_tool_paths import source_position
from harness.impl.codex.ids_conversation_types import CodexAttentionId, CodexTurnId

# Only these lines can change the result, so the scan parses no other line.
# The calls of a turn with an end do not change it.
_TURN_MARKERS = (b'"task_started"', b'"task_complete"', b'"turn_aborted"', b'"Plan"')
_OPEN_TURN_MARKERS = (*_TURN_MARKERS, b'"call_id"')


@dataclasses.dataclass(frozen=True)
class OpenWork:
    """Hold the open turn, its calls with no result, and the plan that waits for the next turn start."""

    turn: CodexTurnId | None = None
    calls: tuple[tools.ExecRecord, ...] = ()
    plan_id: CodexAttentionId | None = None


def open_work_before(source_path: str, raw_position: str) -> OpenWork:
    """Find the turn and the plan that are open before a line of a rollout.

    The scan stops at the nearest turn start. A call with a result has
    finished, or it runs in the background, so it does not come with the
    turn. A turn with an end is not open, but its proposed plan waits for the
    next turn start. A child rollout starts with a copy of its parent's
    history, and a turn start in that copy is not a turn of the child.

    Returns:
        The open turn and plan, or no open work.

    """
    end_position = source_position(raw_position)
    if end_position is None:
        return OpenWork()
    scan = _OpenWorkScan(source_path)
    for line in backward_lines(source_path, end_position):
        if scan.ends_at(scan.record(line)):
            return scan.open_work
    return OpenWork()


@dataclasses.dataclass
class _OpenWorkScan:
    source_path: str
    answered: set[str] = dataclasses.field(default_factory=set)
    calls: list[tools.ExecRecord] = dataclasses.field(default_factory=list)
    turn_ended: bool = False
    plan_id: CodexAttentionId | None = None
    open_work: OpenWork = dataclasses.field(default_factory=OpenWork)

    def record(self, line: bytes) -> record_terminal_records.RolloutRecord | None:
        markers = _TURN_MARKERS if self.turn_ended else _OPEN_TURN_MARKERS
        if not any(marker in line for marker in markers):
            return None
        try:
            return rollout.parse_line(line.decode())
        except (UnicodeDecodeError, ValueError):
            return None

    def ends_at(self, record: record_terminal_records.RolloutRecord | None) -> bool:
        if isinstance(record, tasks.TaskStartedRecord):
            self.open_work = self._work_of(record)
            return True
        if isinstance(record, (tasks.TaskCompleteRecord, tasks.TurnAbortedRecord)):
            self.turn_ended = True
        elif isinstance(record, interactions.PlanRecord):
            self._keep_plan(record)
        elif not self.turn_ended:
            self._add_call(record)
        return False

    def _keep_plan(self, plan: interactions.PlanRecord) -> None:
        # The scan goes backward, so the first plan that it finds is the
        # newest. The newest plan replaces an older plan, as in translator memory.
        if self.plan_id is None and plan.id:
            self.plan_id = CodexAttentionId(plan.id)

    def _add_call(self, record: record_terminal_records.RolloutRecord | None) -> None:
        if isinstance(record, tools.ExecResultRecord):
            self.answered.add(record.call_id)
        elif isinstance(record, tools.ExecRecord) and record.call_id not in self.answered:
            self.calls.append(record)

    def _work_of(self, started: tasks.TaskStartedRecord) -> OpenWork:
        if not _child_owned(self.source_path, started):
            return OpenWork()
        if self.turn_ended or not started.turn:
            return OpenWork(plan_id=self.plan_id)
        turn = CodexTurnId(started.turn)
        return OpenWork(turn, _in_turn(self.calls, turn), self.plan_id)


def _child_owned(source_path: str, started: tasks.TaskStartedRecord) -> bool:
    fork_epoch = rollout_subagent_metadata.subagent_fork_epoch(source_path)
    return fork_epoch is None or rollout_subagent_body.is_child_bootstrap(started, fork_epoch)


def _in_turn(calls: list[tools.ExecRecord], turn: CodexTurnId) -> tuple[tools.ExecRecord, ...]:
    # An older record names no turn, but each call after the start is in it.
    in_turn = (dataclasses.replace(call, turn=call.turn or turn) for call in calls)
    return tuple(in_turn)
