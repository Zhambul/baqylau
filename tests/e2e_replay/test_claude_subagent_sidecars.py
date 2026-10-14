# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude subagents whose sidecar tells more than their start hook."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.event_conversation import MessageCreated
from tests import storage_reads
from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

WORKER = "aworker"


# Harness limit: claude_code only. Only Claude Code has in-process teammates.
def test_teammate_with_late_sidecar_is_a_teammate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show a teammate as a teammate when its sidecar comes after its start hook.

    Claude Code writes the sidecar after the SubagentStart hook returns, so the
    hook says "child". Before, the first role stayed, and each teammate showed
    as a child.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_teammate_late_sidecar.jsonl")
    assert files.actor(WORKER).role == "teammate"


# Harness limit: claude_code only. Only Claude Code has in-process teammates.
def test_old_agent_name_does_not_stop_lead(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the lead after a message from a teammate that has the name of an older agent.

    Before, the source read raised for the two sidecars with one name, and the
    lead transcript was not read after the message.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_agent_name_again.jsonl")
    facts = storage_reads.page_from(files.application.canonical_events, 0, storage_reads.MAX_PAGE)
    message_facts = [fact for fact in facts if isinstance(fact.payload, MessageCreated)]
    texts = [_text(fact.payload) for fact in message_facts]
    assert "Thanks, the work is done." in texts
    assert WORKER in {str(fact.actor_id) for fact in message_facts}


# Harness limit: claude_code only. Only Claude Code writes the parent of a subagent in its sidecar.
def test_teammate_fork_has_teammate_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show a fork that a teammate starts under the teammate, not under the lead.

    The start hook of the fork names no parent, so it says the lead. Before,
    the lead stayed the parent, and the source also gave the lead.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_fork_of_teammate.jsonl")
    assert str(files.actor(WORKER).parent_actor_id) == LEAD
    assert str(files.actor("afork").parent_actor_id) == WORKER


def _text(payload: object) -> str:
    content = payload.content if isinstance(payload, MessageCreated) else None
    return str(getattr(content, "text", ""))
