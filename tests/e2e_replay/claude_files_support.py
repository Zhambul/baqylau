# Copyright (c) 2026 Zhambyl Yermagambet
"""Play the steps of a Claude session on real files, and read the application after each part.

A step fixture has one step on each line, in the order of the live session.
The first key of a step names its kind:
- `{"file": "lead", "record": ...}` appends a record to the lead transcript;
- `{"file": "<agent>", "record": ...}` appends a record to a child transcript;
- `{"meta": "<agent>", "document": ...}` writes the meta file of a child;
- `{"hook": ...}` delivers a hook through the real Claude hook gateway;
- `{"tick": true}` runs the loops, as the daemon does before a later hook comes.
The real interpreter reads the real files, so each source and each hook gets
the actor that the daemon gives it.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

from domain.ids import SessionId
from engine.interpret.loop import Interpreter
from harness.impl.claude_code.hooks.gateway import ClaudeHookGateway
from harness.models.hooks import HarnessHookRequest
from tests.e2e_replay import claude_turn_support as support
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    from pathlib import Path

    from domain.actor_state import ActorFacts

ENCODING = "utf-8"
LEAD = f"{support.SESSION_ID}:lead"
LEAD_FILE = "lead"
TICKS = 3


class ClaudeFiles:
    """Write a lead transcript and its child files, and deliver hooks, in the steps of a fixture."""

    def __init__(self, directory: Path) -> None:
        """Start with an empty lead transcript."""
        self.application = ProviderGraph()
        self.directory = directory
        self.transcript = directory / f"{support.SESSION_ID}.jsonl"
        self.subagents = directory / support.SESSION_ID / "subagents"
        self.subagents.mkdir(parents=True)
        self.transcript.touch()
        self._hooks = 0

    def play(self, fixture: str) -> None:
        """Play all steps of one fixture."""
        for line in (support.FIXTURES / fixture).read_text(encoding=ENCODING).splitlines():
            step = json.loads(line)
            kind = next(iter(step))
            if kind == "hook":
                self._hook(step[kind])
            elif kind == "meta":
                (self.subagents / f"agent-{step[kind]}.meta.json").write_text(
                    json.dumps(step["document"]), encoding=ENCODING,
                )
            elif kind == "file":
                self._append(step[kind], step["record"])
            else:
                self.tick()

    def tick(self) -> None:
        """Run the interpreter and the reaction loop."""
        for _ in range(TICKS):
            self.application.provider("interpreter", Interpreter).tick()
            self.application.reaction_loop.tick()

    def restart(self) -> None:
        """Start a new daemon on the same store."""
        self.application = ProviderGraph()

    def actor(self, actor_id: str) -> ActorFacts:
        """Read one actor.

        Returns:
            The actor facts.

        """
        state = self.application.session_data.read(SessionId(support.SESSION_ID))
        assert state is not None
        return next(actor for actor in state.actors if actor.actor_id == actor_id)

    def _append(self, file: str, record: object) -> None:
        path = self.transcript if file == LEAD_FILE else self.subagents / f"agent-{file}.jsonl"
        with path.open("a", encoding=ENCODING) as appended:
            appended.write(f"{json.dumps(record)}\n")

    def _hook(self, document: dict[str, object]) -> None:
        # Each hook runs in a new process, so each delivery has its own process id.
        self._hooks += 1
        body = {
            **document,
            "session_id": support.SESSION_ID,
            "transcript_path": str(self.transcript),
            "cwd": str(self.directory),
        }
        request = HarnessHookRequest(
            payload=json.dumps(body).encode(ENCODING),
            terminal_window_id=None,
            harness_process_id=os.getpid(),
            account_id=None,
            account_display_name=None,
            client_process_id=self._hooks,
        )
        self.application.raw_events.record(ClaudeHookGateway().receive_hook(request).raw_events)
        self.tick()
