# Copyright (c) 2026 Zhambyl Yermagambet
"""A busy Codex send refuses only a slash command, not a message that starts with a path."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.plugin import build_plugin
from harness.models import controls as control_models
from harness.models.session import Session
from harness.runtime import HarnessRuntimeConfig
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import (
    codex_screen_support as screens,
    control_state_values as state_values,
    support_controls,
    support_values,
    vocabulary as fixture,
)

if TYPE_CHECKING:
    from pathlib import Path

PATH_MESSAGE = "/Users/me/project/src/server.py fails at start. Find the cause."


def test_busy_path_message_is_queued(tmp_path: Path) -> None:
    """Queue a busy message whose first word is a path, not a command name.

    Codex sends such a message as a prompt. Before, each text that started
    with "/" was refused as a slash command.
    """
    terminal = FakeTerminal()

    outcome = _busy_send(tmp_path, terminal, PATH_MESSAGE)

    assert outcome.status == control_models.MessageDeliveryStatus.QUEUED
    assert not terminal.submitted
    assert terminal.keys[-1][1] == "tab"
    assert [insertion[1] for insertion in terminal.inserted] == [PATH_MESSAGE]


def test_busy_user_prompt_command_is_refused(tmp_path: Path) -> None:
    """Refuse a busy user prompt command, as a built-in command is refused."""
    prompts = tmp_path / "codex-home" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "release-notes.md").write_text("Write the release notes.\n", encoding=fixture.TEXT_ENCODING)
    terminal = FakeTerminal()

    outcome = _busy_send(tmp_path, terminal, "/release-notes v2")

    assert outcome.status == control_models.ControlAcknowledgement.REJECTED
    assert not terminal.submitted


def _busy_send(
    tmp_path: Path, terminal: FakeTerminal, text: str,
) -> control_models.ControlResult | control_models.MessageDeliveryResult:
    screens.CodexScreen(terminal, "", working=True)
    session = Session(
        state_values.PRIMARY_SESSION, state_values.PRIMARY_ACTOR, str(tmp_path / "rollout.jsonl"), str(tmp_path),
    )
    plugin = build_plugin(HarnessRuntimeConfig("codex", tmp_path / "codex-home"))
    return support_values.controller_of(plugin).execute(
        control_models.SendText(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text=text),
        support_controls.control_context(session, terminal.plugin(), lead_active=True),
    )
