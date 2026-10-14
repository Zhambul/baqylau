# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Monitor that ends after the daemon restarts."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path


# Harness limit: claude_code only. Only Claude Code has a Monitor tool.
@pytest.mark.parametrize("end", ["stopped", "expired"])
def test_monitor_ends_after_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str) -> None:
    """End a Monitor whose arm the restarted daemon did not see.

    A stop and an expiry notice name only the task. The daemon finds the
    Monitor call of that task in the transcript. The result of the stop names
    the same task, but it is not the Monitor call.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_monitor_armed.jsonl")
    assert files.actor(LEAD).background.running_shell_ids == ("call-monitor",)

    files.restart()
    files.play(f"steps_claude_monitor_{end}.jsonl")

    lead = files.actor(LEAD)
    assert (lead.background.running_shell_ids, lead.status) == ((), "awaiting_response")
