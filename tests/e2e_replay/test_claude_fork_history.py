# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude fork whose transcript starts with a copy of its parent's history."""

from __future__ import annotations

import os
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain.ids import SessionId
from engine.interpret.loop import Interpreter
from tests.e2e_replay import claude_turn_support as support
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    from pathlib import Path

    from domain.actor_state import ActorFacts
    from tests.plugin_tests.support_values import JsonValue

LEAD_FIXTURE = support.FIXTURES / "audit_claude_fork_lead.jsonl"
FORK_FIXTURE = support.FIXTURES / "audit_claude_fork_child.jsonl"
FORK_META = '{"agentType":"fork","isFork":true,"description":"Read the files","toolUseId":"call-fork","spawnDepth":1}'
ENCODING = "utf-8"
HOOK_EVENT = "hook_event_name"
FIRST_ANSWER = 5
NOTIFICATION = 6


# Harness limit: claude_code only. Only Claude Code forks copy the parent's history into the child transcript.
@pytest.mark.parametrize("meta_first", [True, False], ids=["meta-first", "transcript-first"])
def test_fork_copy_starts_no_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, meta_first: bool) -> None:
    """Leave the lead waiting for its user after the fork finished.

    A fork transcript starts with a copy of its parent's history. Here the
    copy has an Agent call that failed in the parent before the fork started.
    The copy is not work of the fork: when it starts the failed call again,
    the lead waits for that call for ever, and its tab stays blue. Only the
    meta file tells that a child is a fork, so a child is not read before its
    meta file is there.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    session = _ForkSession(tmp_path)
    session.start()
    session.fork(meta_first=meta_first)
    session.finish()
    lead, fork = session.actors()
    assert not lead.running_assignment_ids_internal
    assert lead.status == "awaiting_response"
    assert fork.name == "Read the files"


class _ForkSession:
    """Write a lead and a fork transcript in steps, and read the application after each step."""

    def __init__(self, directory: Path) -> None:
        self.application = ProviderGraph()
        self.transcript = directory / "session-one.jsonl"
        self.subagents = directory / "session-one" / "subagents"
        self.lead_lines = LEAD_FIXTURE.read_text(encoding=ENCODING).splitlines(keepends=True)

    def start(self) -> None:
        """Write the prompt and both Agent calls; the first call fails."""
        _append(self.transcript, self.lead_lines[:FIRST_ANSWER])
        self._deliver({HOOK_EVENT: "SessionStart"})
        self._deliver({
            HOOK_EVENT: "PostToolUseFailure",
            "tool_name": "Agent",
            "tool_use_id": "call-failed",
            "tool_input": {"description": "Read the files", "prompt": "Read the files."},
            "error": "Teammates cannot spawn other teammates.",
        })

    def fork(self, *, meta_first: bool) -> None:
        """Start the fork with its copy of the parent's history, and end the lead turn."""
        self.subagents.mkdir(parents=True)
        meta = self.subagents / "agent-afork.meta.json"
        if meta_first:
            meta.write_text(FORK_META, encoding=ENCODING)
        (self.subagents / "agent-afork.jsonl").write_text(FORK_FIXTURE.read_text(encoding=ENCODING), encoding=ENCODING)
        self._tick()
        meta.write_text(FORK_META, encoding=ENCODING)
        _append(self.transcript, self.lead_lines[FIRST_ANSWER:NOTIFICATION])
        self._deliver({HOOK_EVENT: "Stop", "prompt_id": "prompt-one"})

    def finish(self) -> None:
        """Deliver the notification of the finished fork and the lead's answer to it."""
        _append(self.transcript, self.lead_lines[NOTIFICATION:])
        self._deliver({HOOK_EVENT: "Stop", "prompt_id": "prompt-two"})

    def actors(self) -> tuple[ActorFacts, ActorFacts]:
        """Read the lead and the fork.

        Returns:
            The lead and the fork.

        """
        state = self.application.session_data.read(SessionId(support.SESSION_ID))
        assert state is not None
        lead = next(actor for actor in state.actors if actor.parent_actor_id is None)
        fork = next(actor for actor in state.actors if actor.actor_id == "afork")
        return lead, fork

    def _deliver(self, document: dict[str, JsonValue]) -> None:
        hook = support.hook(
            {"transcript_path": str(self.transcript), "cwd": str(self.transcript.parent), **document},
            f"hook-{document[HOOK_EVENT]}-{document.get('prompt_id', '')}",
        )
        self.application.raw_events.record((replace(hook, harness_process_id=os.getpid()),))
        self._tick()

    def _tick(self) -> None:
        # The daemon runs its loops after each hook, and between hooks too.
        for _ in range(2):
            self.application.provider("interpreter", Interpreter).tick()
            self.application.reaction_loop.tick()


def _append(transcript: Path, lines: list[str]) -> None:
    with transcript.open("a", encoding=ENCODING) as appended:
        appended.writelines(lines)
