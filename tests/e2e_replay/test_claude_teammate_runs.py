# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude teammate that runs two times."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from domain.event_actor import ActorAssignmentFinished
from domain.ids import ActorId, SessionId
from harness.impl.claude_code.canonical.transcript_event_source import ClaudeTranscriptRawEventSource
from harness.models.raw_events import RawEventSourceContext
from tests.e2e_replay import claude_turn_support as support
from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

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


# Harness limit: claude_code only. Only Claude Code has in-process teammates.
def test_reused_teammate_name_finishes_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Finish each run of a teammate that took the name of a stopped teammate.

    An idle notice names only the teammate name. The notice comes from the
    last teammate with that name that the lead started before the notice,
    not from the teammate with the newest sidecar. The spawn result names its
    agent, so only that agent matches it.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = _teammate_name_taken(tmp_path)

    finished = [
        str(fact.payload.assignment_id)
        for fact in support.events(files.application)
        if isinstance(fact.payload, ActorAssignmentFinished)
    ]
    assert finished == ["call-one", "call-two", "call-two"]


# Harness limit: claude_code only. Only Claude Code has in-process teammates.
def test_reread_idle_notice_keeps_its_teammate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give an idle notice that the lead transcript source reads again to the teammate that sent it.

    A new source reads the whole transcript again, after a later teammate
    took the name. The first notice still belongs to the first teammate, not
    to the teammate with the newest sidecar.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = _teammate_name_taken(tmp_path)
    source = ClaudeTranscriptRawEventSource(RawEventSourceContext(
        session_id=SessionId(support.SESSION_ID),
        lead_actor_id=ActorId(LEAD),
        actor_id=ActorId(LEAD),
        parent_actor_id=None,
        source_reference=str(files.transcript),
    ))

    notices = [raw for raw in source.read(None) if b"idle_notification" in raw.payload]
    assert [str(notice.actor_id) for notice in notices] == ["aworker-one", "aworker-two", "aworker-two"]


def _teammate_name_taken(tmp_path: Path) -> ClaudeFiles:
    """Play a teammate, then a later teammate with the same name and a newer sidecar, with two runs.

    Returns:
        The played files.

    """
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_teammate_name_first.jsonl")
    files.play("steps_claude_teammate_name_taken.jsonl")
    sidecar = files.subagents / "agent-aworker-two.meta.json"
    newer = sidecar.stat().st_mtime + 5
    os.utime(sidecar, (newer, newer))
    files.play("steps_claude_teammate_name_runs.jsonl")
    return files
