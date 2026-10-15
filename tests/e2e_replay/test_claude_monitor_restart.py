# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Monitor across a daemon restart."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain.event_shell import ShellProgressed
from tests.e2e_replay import claude_turn_support as support
from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles
from tests.plugin_tests.support_values import text_of

if TYPE_CHECKING:
    from pathlib import Path

MONITOR = "call-monitor"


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
    assert files.actor(LEAD).background.running_shell_ids == (MONITOR,)

    files.restart()
    files.play(f"steps_claude_monitor_{end}.jsonl")

    lead = files.actor(LEAD)
    assert (lead.background.running_shell_ids, lead.status) == ((), "awaiting_response")


# Harness limit: claude_code only. Only Claude Code has a Monitor tool.
def test_monitor_events_after_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show each Monitor event that comes after a daemon restart.

    An event names only the task. The restarted daemon finds the Monitor call
    of that task in the transcript. The record names each event, so the first
    event after the restart is not a copy of the first event before it.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_monitor_armed.jsonl")
    files.play("steps_claude_monitor_event_one.jsonl")

    files.restart()
    files.play("steps_claude_monitor_event_two.jsonl")
    files.play("steps_claude_monitor_event_two.jsonl")

    progressed = [
        (str(fact.payload.shell_id), text_of(fact.payload.content))
        for fact in support.events(files.application)
        if isinstance(fact.payload, ShellProgressed)
    ]
    events = [(shell, text) for shell, text in progressed if text.startswith("ERROR")]
    assert events == [(MONITOR, "ERROR one"), (MONITOR, "ERROR two"), (MONITOR, "ERROR two")]
