# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a launch and a model call after the daemon closed the model terminal."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, cast

import pytest

from inference import contract, default as inference_default, options as inference_options
from inference.errors import ModelUnavailableError
from terminal.impl.pty.plugin import pty_plugin
from terminal.models.tabs import TabOpenRequest
from tests import terminal_pty_fixture as pty_fixture
from tests.inference_support import Audit, Usage

if TYPE_CHECKING:
    from pathlib import Path

    from audit.recorder import AuditRecorder

MAXIMUM_SECONDS = 2.0
EXECUTABLE_MODE = 0o755


def test_closed_terminal_starts_no_program() -> None:
    """Refuse a launch after the terminal is closed.

    The daemon closes the model terminal when it stops. A model call that
    tries its next provider must not start a program that nothing closes.
    """
    plugin = pty_plugin()
    plugin.close()
    opened = plugin.tabs.open_tab(TabOpenRequest(pty_fixture.TEST_WORKING_DIRECTORY, pty_fixture.CAT_COMMAND, ""))
    assert not opened.succeeded
    assert not plugin.metadata.windows()


def test_closed_model_terminal_starts_no_provider(tmp_path: Path) -> None:
    """Stop the provider attempts at once when the model terminal is closed.

    Each attempt must fail before it starts a program. A program that starts
    after the close has no window that the daemon closes.
    """
    provider = tmp_path / "provider"
    provider.write_text("#!/bin/sh\nsleep 1\n", encoding="utf-8")
    provider.chmod(EXECUTABLE_MODE)
    terminal = pty_plugin()
    terminal.close()
    model = inference_default.DefaultModelFactory(
        terminal,
        Usage(),
        cast("AuditRecorder", Audit()),
        inference_options.DefaultModelOptions(executable_resolver=lambda _name: str(provider)),
    ).small()
    started = time.monotonic()
    with pytest.raises(ModelUnavailableError):
        model.send(contract.ModelPromptRequest("Name this session", "session-one"))
    assert time.monotonic() - started < MAXIMUM_SECONDS
    assert not terminal.metadata.windows()
