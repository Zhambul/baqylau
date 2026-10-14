# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude subagent that calls an agent of its own."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

REVIEWER = "areview"


# Harness limit: claude_code only. A Claude subagent can run an Agent call of its own.
@pytest.mark.parametrize("end", ["returns", "fails"])
def test_subagent_works_on_after_its_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str) -> None:
    """Keep a subagent running after an Agent call of its own returns or fails.

    The subagent gives the work, so it holds the assignment, and the idle lead
    waits only for the subagent. Before, the lead held the nested assignment
    and showed executing, and the end of the call ended the subagent.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_nested_agent_start.jsonl")
    lead = files.actor(LEAD)
    assert (lead.status, lead.running_assignment_ids_internal) == ("awaiting_background", ("call-review",))
    assert files.actor(REVIEWER).running_assignment_ids_internal == ("call-search",)

    files.play(f"steps_claude_nested_agent_{end}.jsonl")

    reviewer = files.actor(REVIEWER)
    assert (reviewer.state, reviewer.running_assignment_ids_internal) == ("running", ())
    assert files.actor(LEAD).running_assignment_ids_internal == ("call-review",)
