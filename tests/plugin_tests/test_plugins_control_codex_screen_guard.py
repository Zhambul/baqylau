# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex controls type only into a visible composer, and the browser text does not join the draft."""

from __future__ import annotations

from functools import partial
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
)

if TYPE_CHECKING:
    from pathlib import Path

APPROVAL_SCREEN = """\
\u2022 Working (8s \u2022 esc to interrupt)

  Would you like to run the following command?

  $ rm -rf build

\u203a 1. Yes, proceed (y)
  2. Yes, and don't ask again for commands that start with `rm -rf` (p)
  3. No, and tell Codex what to do differently (esc)

  Press enter to confirm or esc to cancel
"""


def _execute(
    tmp_path: Path, terminal: FakeTerminal, request: control_models.ControlRequest, *, lead_active: bool = False,
) -> control_models.ControlResult | control_models.MessageDeliveryResult:
    rollout = str(tmp_path / "rollout.jsonl")
    session = Session(state_values.PRIMARY_SESSION, state_values.PRIMARY_ACTOR, rollout, str(tmp_path))
    plugin = build_plugin(HarnessRuntimeConfig("codex", tmp_path / "codex-home"))
    return support_values.controller_of(plugin).execute(
        request, support_controls.control_context(session, terminal.plugin(), lead_active=lead_active),
    )


def test_busy_send_refuses_a_command_approval(tmp_path: Path) -> None:
    """Refuse a busy send while Codex asks to run a command.

    Enter in the approval selects "Yes, proceed", so a pasted message would run
    the command with no approval, and the message would be lost.
    """
    terminal = FakeTerminal(screen_text=APPROVAL_SCREEN)
    request = control_models.SendText(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text="hi")

    outcome = _execute(tmp_path, terminal, request, lead_active=True)

    assert not terminal.submitted
    assert outcome.status == control_models.ControlAcknowledgement.REJECTED


def test_busy_send_replaces_the_terminal_draft(tmp_path: Path) -> None:
    """Send the browser message alone, as an idle send does; Codex does not join it to the draft."""
    terminal = FakeTerminal()
    screen = screens.CodexScreen(terminal, "also check the docs", working=True)
    request = control_models.SendText(
        state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text="update the README",
    )

    outcome = _execute(tmp_path, terminal, request, lead_active=True)

    assert outcome.status == control_models.MessageDeliveryStatus.QUEUED
    assert [submission[1] for submission in terminal.submitted] == ["update the README"]
    assert screen.draft_at_submit == [""]


def test_model_control_keeps_the_terminal_draft(tmp_path: Path) -> None:
    """Open the model picker from an empty composer, then put the draft back."""
    terminal = FakeTerminal()
    screen = screens.CodexScreen(terminal, "fix the flaky login test")
    request = control_models.SelectModel(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, "gpt-5.5")

    outcome = _execute(tmp_path, terminal, request)

    assert outcome.status == control_models.ControlAcknowledgement.ACKNOWLEDGED
    assert (screen.draft_at_submit, screen.chosen[0]) == ([""], "gpt-5.5")
    assert screen.draft == "fix the flaky login test"


def test_slash_command_leaves_the_composer(tmp_path: Path) -> None:
    """Confirm /compact, for which Codex writes no prompt record, when it leaves the composer."""
    rollout = tmp_path / "rollout.jsonl"
    rollout.write_text("", encoding="utf-8")
    terminal = FakeTerminal(screen_text=screens.wrapped_composer(""))
    terminal.submit_text = partial(screens.compact_on_submit, terminal, rollout)  # type: ignore[method-assign]
    request = control_models.SendText(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, "/compact")

    outcome = _execute(tmp_path, terminal, request)

    assert outcome.status == control_models.MessageDeliveryStatus.SENT
