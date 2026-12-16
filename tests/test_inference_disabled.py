# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep disabled providers out of internal model requests."""

from unittest.mock import Mock

import pytest

from inference.contract import ModelPromptRequest
from inference.default import DefaultModelFactory
from inference.errors import ModelUnavailableError
from inference.options import DefaultModelOptions
from naming.title_answer import TITLE_FORMAT
from tests.harness_names import CLAUDE_CODE_HARNESS, CODEX_HARNESS
from tests.http_test_server_runtime import application
from tests.inference_support import InferenceTerminal, Usage, provider_command

TITLE_REQUEST = ModelPromptRequest("name this", answer_format=TITLE_FORMAT)
ANSWER = '{"title":"Specific session title"}'


def test_provider_selection_follows_live_settings() -> None:
    """Apply settings to an existing model and refuse work when no provider is enabled."""
    settings = application().new_sessions
    terminal = InferenceTerminal(("rate limit exceeded", ANSWER, ANSWER))
    options = DefaultModelOptions(executable_available=lambda _: True, hidden_harnesses=settings.hidden_harnesses)
    model = DefaultModelFactory(terminal.plugin(), Usage(), Mock(), options).small()

    settings.set_harness_enabled(CLAUDE_CODE_HARNESS, enabled=False)
    model.send(TITLE_REQUEST)
    settings.set_harness_enabled(CODEX_HARNESS, enabled=False)
    with pytest.raises(ModelUnavailableError):
        model.send(TITLE_REQUEST)
    settings.set_harness_enabled(CLAUDE_CODE_HARNESS, enabled=True)
    model.send(TITLE_REQUEST)

    assert [provider_command(tab)[0] for tab in terminal.opened_tabs] == ["codex", "codex", "claude"]


def test_disable_during_attempt_blocks_fallback_and_retry() -> None:
    """Check the current selection again before the next process starts."""
    terminal = InferenceTerminal(("rate limit exceeded",))
    hidden = Mock(side_effect=[(), (), (CLAUDE_CODE_HARNESS, CODEX_HARNESS), (CLAUDE_CODE_HARNESS, CODEX_HARNESS)])
    options = DefaultModelOptions(executable_available=lambda _: True, hidden_harnesses=hidden)
    model = DefaultModelFactory(terminal.plugin(), Usage(), Mock(), options).small()

    with pytest.raises(ModelUnavailableError):
        model.send(TITLE_REQUEST)

    assert [provider_command(tab)[0] for tab in terminal.opened_tabs] == ["codex"]
