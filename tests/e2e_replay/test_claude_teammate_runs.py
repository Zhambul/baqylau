# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude teammate that runs two times."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.e2e_replay.claude_files_support import ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

WORKER = "aworker"


# Harness limit: claude_code only. Only Claude Code has in-process teammates.
def test_teammate_second_run_is_a_new_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show a teammate as running in its second run, and as finished after it.

    Each run sends its own start and stop hooks, with the same bytes. Before,
    the start and the stop of the second run had the names of the first ones,
    so the store dropped them.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_teammate_first_run.jsonl")
    assert files.actor(WORKER).state == "finished"

    files.play("steps_claude_teammate_second_run.jsonl")
    assert files.actor(WORKER).state == "running"

    files.play("steps_claude_teammate_second_stop.jsonl")
    assert files.actor(WORKER).state == "finished"
