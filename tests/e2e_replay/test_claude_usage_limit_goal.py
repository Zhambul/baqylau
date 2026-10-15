# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude goal through a usage limit."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.ids import SessionId
from tests.e2e_replay import claude_turn_support as support
from tests.e2e_replay.claude_files_support import ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from domain.session_state import SessionGoal

OBJECTIVE = "continue until all of the tasks are done"


def _goal(files: ClaudeFiles) -> SessionGoal | None:
    state = files.application.session_data.read(SessionId(support.SESSION_ID))
    assert state is not None
    return state.session.goal


# Harness limit: claude_code only. Only Claude Code reports a usage limit with a StopFailure hook.
def test_usage_limit_keeps_the_goal_objective(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show the goal as usage limited at the limit, and as active when Claude Code continues.

    The StopFailure hook names no objective. Before, the goal lost its
    objective at the limit, so the goal card did not show.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_goal_usage_limit.jsonl")

    goal = _goal(files)
    assert goal is not None
    assert (goal.objective, goal.state, goal.reason) == (OBJECTIVE, "usage_limited", "rate_limit")

    files.play("steps_claude_usage_limit_reset.jsonl")
    goal = _goal(files)
    assert goal is not None
    assert (goal.objective, goal.state) == (OBJECTIVE, "active")
