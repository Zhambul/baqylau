# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a session title from the answer of the small model."""

from __future__ import annotations

import json

import pytest

from naming.generator import TitleGenerator
from tests.inference_support import InferenceTerminal, factory, provider_command

TITLE = "Fix login bug now"
# A model can ignore the schema and put the JSON object in a Markdown fence.
FENCED_ANSWER = f'```json\n{{"title": "{TITLE}"}}\n```'
SCHEMA_OPTIONS = frozenset(("--output-schema", "--json-schema"))


def _codex_output(text: str) -> str:
    message = {"id": "item_0", "type": "agent_message", "text": text}
    return json.dumps({"type": "item.completed", "item": message})


def _claude_output(text: str) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text})


@pytest.mark.parametrize(
    "outputs",
    [(_codex_output(FENCED_ANSWER),), ("rate limit exceeded", _claude_output(FENCED_ANSWER))],
    ids=["codex", "claude"],
)
def test_fenced_answer_gives_a_clean_title(outputs: tuple[str, ...]) -> None:
    """Stop the title at its closing quote.

    The title search ran on the raw output, where the answer is an escaped
    JSON string. There it took the escaped closing quote as a part of the
    title, and the title became `Fix login bug now"}`.
    """
    terminal = InferenceTerminal(outputs)

    title = TitleGenerator(factory(terminal)).generate("Fix the login bug", "session-one")

    assert title == TITLE
    for launch in terminal.opened_tabs:
        assert SCHEMA_OPTIONS & set(provider_command(launch))
