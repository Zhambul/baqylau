# Copyright (c) 2026 Zhambyl Yermagambet
"""Give an extension the plain answer of the model of the size that it asks for."""

from __future__ import annotations

import json
from typing import Literal

import pytest
from baqylau_extension_api.models.inference import InferenceReply, InferenceRequest

from extensions.inference_access import HostInferenceService
from tests.inference_support import InferenceTerminal, factory, provider_command

EXTENSION_ID = "baqylau.git"
PROMPT = "Write a Git commit message for the staged changes. Reply with only the message."
# A valid commit message has fewer words than a session title.
ANSWER = "Fix typo"
SCHEMA_OPTIONS = frozenset(("--output-schema", "--json-schema"))


def _codex_output(text: str) -> str:
    message = {"id": "item_0", "type": "agent_message", "text": text}
    return json.dumps({"type": "item.completed", "item": message})


def _claude_output(text: str) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text})


@pytest.mark.parametrize(
    "outputs",
    [(_codex_output(ANSWER),), ("rate limit exceeded", _claude_output(ANSWER))],
    ids=["codex", "claude"],
)
def test_short_plain_answer_reaches_extension(outputs: tuple[str, ...]) -> None:
    """Give the plain answer, and force no title form on it.

    The small model forced the title schema and the 3-word title rule on each
    prompt. So a valid short commit message failed on each attempt, and the
    extension said that no model answered.
    """
    terminal = InferenceTerminal(outputs)

    reply = HostInferenceService(factory(terminal), EXTENSION_ID).infer(InferenceRequest(prompt=PROMPT))

    assert reply == InferenceReply(text=ANSWER)
    for launch in terminal.opened_tabs:
        assert not SCHEMA_OPTIONS & set(provider_command(launch))


@pytest.mark.parametrize("size", ["mid", "big"])
def test_an_unconfigured_size_is_unavailable(size: Literal["mid", "big"]) -> None:
    """Give the unavailable state for a size that has no model, not an error."""
    service = HostInferenceService(factory(InferenceTerminal(())), EXTENSION_ID)

    reply = service.infer(InferenceRequest(size=size, prompt=PROMPT))

    assert reply.status == "unavailable"
