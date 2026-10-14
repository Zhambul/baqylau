# Copyright (c) 2026 Zhambyl Yermagambet
"""Bound one host model call, wait for it cheaply, and pass its prompt on the standard input."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from baqylau_extension_api.manifest.processes import MODEL_CALL_SECONDS
from baqylau_extension_api.models.inference import InferenceRequest

from extensions.inference_access import HostInferenceService
from inference import options
from tests.inference_support import FakeClock, InferenceTerminal, factory, provider_command

if TYPE_CHECKING:
    from terminal.models import values

LIST_PROMPT = "- src/a.py: fix the parser\n- src/b.py: add a test\nWrite one commit message for these changes."
OPEN_READS = 3


class ClosingTerminal(InferenceTerminal):
    """Close the model window after a few liveness reads, and refuse a full window read."""

    def __init__(self, outputs: tuple[str, ...]) -> None:
        """Start with no liveness read."""
        super().__init__(outputs)
        self.open_reads = 0

    def windows(self) -> tuple[values.WindowInfo, ...]:
        """Refuse the read that walks the process table of each window.

        Raises:
            AssertionError: Always.

        """
        message = "the wait read all windows"
        raise AssertionError(message)

    def window_open(self, _window_id: values.WindowId) -> bool:
        """Tell that the window is open for the first liveness reads.

        Returns:
            True until the last read.

        """
        self.open_reads += 1
        return self.open_reads < OPEN_READS


def _claude_output(text: str) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text})


def _codex_output(text: str) -> str:
    message = {"id": "item_0", "type": "agent_message", "text": text}
    return json.dumps({"type": "item.completed", "item": message})


def test_call_ends_before_the_worker_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """All attempts share one deadline, so hung providers do not keep the call past the host's promise."""
    clock = FakeClock()
    clock.install(monkeypatch)
    terminal = InferenceTerminal(("", "", "", ""), stays_open=True)
    service = HostInferenceService(factory(terminal, timeout=options.DEFAULT_TIMEOUT_SECONDS), "baqylau.git")

    reply = service.infer(InferenceRequest(prompt="Write a Git commit message for the staged changes."))

    assert reply.status == "unavailable"
    assert clock.now <= MODEL_CALL_SECONDS


def test_wait_reads_only_the_model_window() -> None:
    """The wait asks only whether the model window is open, which needs no process-table read."""
    terminal = ClosingTerminal((_claude_output("Fix the parser"),))

    reply = HostInferenceService(factory(terminal), "baqylau.git").infer(InferenceRequest(prompt="Name it."))

    assert (reply.status, terminal.open_reads) == ("replied", OPEN_READS)


@pytest.mark.parametrize(
    ("outputs", "attempt"),
    [((_codex_output("Fix parser"),), 0), (("rate limit exceeded", _claude_output("Fix parser")), 1)],
    ids=["codex", "claude"],
)
def test_list_prompt_is_not_read_as_an_option(outputs: tuple[str, ...], attempt: int) -> None:
    """The prompt goes to the standard input of the CLI, so the CLI does not read a "-" at its start as an option."""
    terminal = InferenceTerminal(outputs)

    HostInferenceService(factory(terminal), "baqylau.git").infer(InferenceRequest(prompt=LIST_PROMPT))

    assert terminal.prompts[attempt] == LIST_PROMPT
    assert LIST_PROMPT not in provider_command(terminal.opened_tabs[attempt])
