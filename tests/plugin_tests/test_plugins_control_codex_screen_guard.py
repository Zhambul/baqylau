# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex controls type only into a visible composer, and the browser text does not join the draft."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

import pytest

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

MESSAGE = "update the README"
MODEL = "gpt-6-luna"
TWO_PARAGRAPHS = "Refactor the parser.\n\nThen add a test for the empty input case."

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
        state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text=MESSAGE,
    )

    outcome = _execute(tmp_path, terminal, request, lead_active=True)

    assert outcome.status == control_models.MessageDeliveryStatus.QUEUED
    assert not terminal.submitted
    assert terminal.keys[-1][1] == "tab"
    assert [insertion[1] for insertion in terminal.inserted] == [MESSAGE]
    assert screen.draft == MESSAGE


def test_busy_send_with_a_numbered_terminal_draft(tmp_path: Path) -> None:
    """Send while busy when the terminal draft starts like a dialog row.

    Before, the composer row "1. also check the docs" read as the cursor row
    of a dialog, so the send was refused with no dialog on the screen.
    """
    terminal = FakeTerminal()
    screens.CodexScreen(terminal, "1. also check the docs", working=True)
    request = control_models.SendText(
        state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text=MESSAGE,
    )

    outcome = _execute(tmp_path, terminal, request, lead_active=True)

    assert outcome.status == control_models.MessageDeliveryStatus.QUEUED
    assert not terminal.submitted
    assert terminal.keys[-1][1] == "tab"
    assert [insertion[1] for insertion in terminal.inserted] == [MESSAGE]


def test_busy_slash_command_is_refused(tmp_path: Path) -> None:
    """Refuse a slash command while Codex works.

    Codex does not queue a command and writes no prompt record for it. Before,
    the send reported QUEUED, and the web queue kept "/compact" until the
    session ended.
    """
    terminal = FakeTerminal()
    screens.CodexScreen(terminal, "", working=True)
    request = control_models.SendText(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, text="/compact")

    outcome = _execute(tmp_path, terminal, request, lead_active=True)

    assert outcome.status == control_models.ControlAcknowledgement.REJECTED
    assert not terminal.submitted


@pytest.mark.parametrize(
    ("draft", "status", "chosen"),
    [
        ("", control_models.ControlAcknowledgement.ACKNOWLEDGED, [MODEL]),
        (TWO_PARAGRAPHS, control_models.ControlAcknowledgement.REJECTED, []),
    ],
)
def test_model_control_needs_an_empty_composer(
    tmp_path: Path, draft: str, status: control_models.ControlAcknowledgement, chosen: list[str],
) -> None:
    """Open the model picker only from an empty composer, and keep a draft as it is.

    The screen does not give the exact draft back. Before, the control
    cleared the draft and put back only its first paragraph, so the rest of
    the draft was lost.
    """
    terminal = FakeTerminal()
    screen = screens.CodexScreen(terminal, draft)
    request = control_models.SelectModel(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, MODEL)

    outcome = _execute(tmp_path, terminal, request)

    assert outcome.status == status
    assert (screen.chosen[:1], screen.draft) == (chosen, draft)


def test_slash_command_leaves_the_composer(tmp_path: Path) -> None:
    """Confirm /compact, for which Codex writes no prompt record, when it leaves the composer."""
    rollout = tmp_path / "rollout.jsonl"
    rollout.write_text("", encoding="utf-8")
    terminal = FakeTerminal(screen_text=screens.wrapped_composer(""))
    terminal.submit_text = partial(screens.compact_on_submit, terminal, rollout)  # type: ignore[method-assign]
    request = control_models.SendText(state_values.PRIMARY_SESSION, state_values.PRIMARY_REQUEST, "/compact")

    outcome = _execute(tmp_path, terminal, request)

    assert outcome.status == control_models.MessageDeliveryStatus.SENT
