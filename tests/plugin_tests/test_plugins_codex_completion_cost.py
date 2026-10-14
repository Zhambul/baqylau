# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the cost of one Codex command completion the same for a long session."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

from harness.impl.codex.canonical import translator_indexes, translator_tool_paths
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.plugin_tests import codex_rollout_support as lines
from tests.plugin_tests.conversation_support import codex_rollout_event

if TYPE_CHECKING:
    import pytest

    from tests.plugin_tests.support_values import JsonValue

TURN = "turn-one"
SHORT_HISTORY = 10
LONG_HISTORY = 400
FIRST_PROCESS = 20_000


def test_completion_parses_only_same_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse only the commands with the same text when a command completes.

    Before, each completion parsed all earlier commands of the session with
    shlex, so a session of n commands cost O(n^2), and the shared engine
    loop fell behind on a long Codex session.
    """
    short = _parses_for_last_completion(monkeypatch, _history(SHORT_HISTORY))
    long = _parses_for_last_completion(monkeypatch, _history(LONG_HISTORY))

    assert long == short


def _parses_for_last_completion(monkeypatch: pytest.MonkeyPatch, documents: list[JsonValue]) -> int:
    translator = _translator_after(documents[:-1])
    parse = Mock(wraps=translator_tool_paths.read_skill_name)
    with monkeypatch.context() as patch:
        patch.setattr(translator_indexes, "read_skill_name", parse)
        patch.setattr(translator_tool_paths, "read_skill_name", parse)
        translator.translate(codex_rollout_event(documents[-1], len(documents)))
    return parse.call_count


def _translator_after(documents: list[JsonValue]) -> CodexCanonicalTranslator:
    translator = CodexCanonicalTranslator()
    for position, document in enumerate(documents):
        translator.translate(codex_rollout_event(document, position))
    return translator


def _history(earlier: int) -> list[JsonValue]:
    documents = [lines.task_started(TURN)]
    for index in range(earlier + 1):
        command = f"echo step-{index}"
        call = lines.exec_call(f"call-{index}", TURN, command)
        completed = lines.command_completed(str(FIRST_PROCESS + index), TURN, command)
        documents.extend((call, completed))
    return documents
