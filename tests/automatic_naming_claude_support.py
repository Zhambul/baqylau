# Copyright (c) 2026 Zhambyl Yermagambet
"""Support for the automatic name of a Claude session, which Claude Code makes."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING
from unittest.mock import Mock

from domain import ids as domain_ids
from harness.impl.claude_code.plugin import plugin as claude_plugin
from harness.models.session import Session
from harness.services import controls as control_services, terminal_gate
from tests import fake_terminal
from tests.plugin_tests import support_controls

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

SESSION_ID = domain_ids.SessionId("11111111-2222-3333-4444-555555555555")
WINDOW_ID = domain_ids.WindowId("7")
TITLE_RECORD = f'{{"type": "agent-name", "agentName": "Fix the parser", "sessionId": "{SESSION_ID}"}}\n'
# The model of Claude Code waits this long for a free gate before it writes the title.
GATE_SECONDS = 3.0
POLL_SECONDS = 0.01


class TitleModel:
    """Act as the model of Claude Code: it makes the title after the "/rename" is typed."""

    def __init__(self, directory: Path) -> None:
        """Create the transcript, the terminal with an empty composer, and the session gate."""
        self.transcript = directory / f"{SESSION_ID}.jsonl"
        self.transcript.write_text("", encoding="utf-8")
        self.terminal = fake_terminal.FakeTerminal(screen_text=support_controls.claude_composer_screen(""))
        self.gate = terminal_gate.SessionTerminalGate()
        self.gate_was_free = False

    def service(self) -> control_services.HarnessControlService:
        """Build the control service of a live Claude session in this terminal.

        Returns:
            The service that shares the gate of this model.

        """
        session = Session(
            SESSION_ID,
            domain_ids.ActorId(f"{SESSION_ID}:lead"),
            str(self.transcript),
            str(self.transcript.parent),
            terminal_window_id=WINDOW_ID,
            plugin=claude_plugin,
        )
        dependencies = Mock()
        dependencies.session_repository.find.return_value = session
        dependencies.terminal_adapter.window_for_session.return_value = WINDOW_ID
        dependencies.terminal_plugin = self.terminal.plugin()
        dependencies.session_data_repository.read.return_value = None
        dependencies.session_data_repository.pending_attention.return_value = ()
        return control_services.HarnessControlService(dependencies, self.gate)

    def answer(self) -> None:
        """Wait for the typed command, see if the gate is free, then write the title record."""
        _wait_for(lambda: bool(self.terminal.submitted))
        self.gate_was_free = _wait_for(self._gate_is_free)
        with self.transcript.open("a", encoding="utf-8") as sink:
            sink.write(TITLE_RECORD)

    def typed(self) -> list[str]:
        """Return the text that the control submitted.

        Returns:
            The submitted text, in order.

        """
        return [text for _window, text, _mode in self.terminal.submitted]

    def _gate_is_free(self) -> bool:
        with self.gate.enter_if_free(SESSION_ID) as entered:
            return entered


def _wait_for(condition: Callable[[], bool]) -> bool:
    deadline = time.monotonic() + GATE_SECONDS
    while not condition():
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)
    return True
