# Copyright (c) 2026 Zhambyl Yermagambet
"""Run a Claude session again when the same CLI process shows it again after /resume."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain.ids import SessionId, WindowId
from engine.interpret.loop import Interpreter
from harness.impl.claude_code.hooks.gateway import ClaudeHookGateway
from harness.models.hooks import HarnessHookRequest
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

WINDOW = WindowId("7")
PROCESS = 4242
FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
TICKS = 3


class _Process:
    """Deliver the hooks of one Claude CLI process in one window."""

    def __init__(self, directory: Path) -> None:
        self.application = ProviderGraph()
        self.directory = directory
        self.deliveries = 0

    def hook(self, session_id: str, document: dict[str, str]) -> None:
        # Each hook runs in a new process, so each delivery has its own process id.
        self.deliveries += 1
        transcript = self.directory / f"{session_id}.jsonl"
        transcript.touch()
        body = {**document, "session_id": session_id, "transcript_path": str(transcript)}
        body["cwd"] = str(self.directory)
        request = HarnessHookRequest(
            json.dumps(body).encode(), WINDOW, PROCESS, None, None, client_process_id=self.deliveries,
        )
        self.application.raw_events.record(ClaudeHookGateway().receive_hook(request).raw_events)
        for _ in range(TICKS):
            self.application.provider("interpreter", Interpreter).tick()
            self.application.reaction_loop.tick()

    def state(self, session_id: str) -> str:
        session_state = self.application.session_data.read(SessionId(session_id))
        assert session_state is not None
        return str(session_state.session.state)


def test_resume_back_runs_the_session_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the first session again when /resume shows it again in the same CLI process.

    Before, its new start had the name of its first start, so the store kept
    the old fact, and the session stayed finished while it ran.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    monkeypatch.setattr("engine.interpret.liveness.process_is_alive", lambda *_arguments: True)
    cli = _Process(tmp_path)
    cli.hook(FIRST, _start("startup"))
    cli.hook(FIRST, _end("resume"))
    cli.hook(SECOND, _start("resume"))
    assert (cli.state(FIRST), cli.state(SECOND)) == ("finished", "running")

    cli.hook(SECOND, _end("clear"))
    cli.hook(FIRST, _start("resume"))
    assert (cli.state(FIRST), cli.state(SECOND)) == ("running", "finished")

    cli.hook(FIRST, _end("prompt_input_exit"))
    assert cli.state(FIRST) == "finished"


def _start(source: str) -> dict[str, str]:
    return {"hook_event_name": "SessionStart", "source": source}


def _end(reason: str) -> dict[str, str]:
    return {"hook_event_name": "SessionEnd", "reason": reason}
