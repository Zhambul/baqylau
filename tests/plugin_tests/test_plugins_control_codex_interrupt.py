# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex interrupt keys."""

from dataclasses import replace
from pathlib import Path

import pytest

from harness.impl.codex.controls import controller_interrupt_delivery
from harness.impl.codex.controls.controller_interrupt import InterruptHandler
from harness.models import controls as control_models
from harness.models.session import Session
from harness.runtime import HarnessRuntimeConfig
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import control_state_values, support_controls

IDLE = "• Ran make test\n\n\u203a Ask Codex to do anything\n\n  ? for shortcuts"
WORKING = "• Working (12s • esc to interrupt)\n\n\u203a Ask Codex to do anything"
SHORT_WAIT_SECONDS = 0.05
FINISHED_TURN = '{"type":"event_msg","payload":{"type":"task_complete","turn_id":"turn-one"}}\n'


ONE_ESCAPE = ("escape",)
TWO_ESCAPES = ("escape", "escape")


@pytest.mark.parametrize(("screen", "escapes"), [(IDLE, ONE_ESCAPE), (WORKING, TWO_ESCAPES)])
def test_second_escape_only_while_codex_works(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, screen: str, escapes: tuple[str, ...],
) -> None:
    """Send a second Esc only while Codex still shows its working state.

    A turn can end just before the interrupt, and then no abort record comes.
    On an idle prompt a second Esc opens the transcript backtrack view.
    """
    monkeypatch.setattr(controller_interrupt_delivery, "INTERRUPT_CONFIRMATION_TIMEOUT_SECONDS", SHORT_WAIT_SECONDS)
    (tmp_path / "rollout.jsonl").write_text(FINISHED_TURN, encoding="utf-8")
    session = Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        str(tmp_path / "rollout.jsonl"),
        str(tmp_path),
    )
    terminal = FakeTerminal(screen_text=screen)

    outcome = InterruptHandler(HarnessRuntimeConfig("codex", tmp_path / "codex-home"))(
        control_models.Interrupt(session.session_id, control_state_values.PRIMARY_REQUEST),
        support_controls.control_context(session, terminal.plugin(), lead_active=True),
    )

    assert outcome.status == control_models.ControlAcknowledgement.INDETERMINATE
    assert tuple(key for _window, key in terminal.keys) == escapes


@pytest.mark.parametrize(("draft", "keys"), [
    ("next prompt", ("escape", "enter")),
    ("next prompt with edits", ONE_ESCAPE),
    ("different draft", ONE_ESCAPE),
])
def test_interrupt_only_submits_the_restored_queue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, draft: str, keys: tuple[str, ...],
) -> None:
    """Leave a draft in the editor if it differs from the queued message."""
    monkeypatch.setattr(controller_interrupt_delivery, "_interrupt_corroborated", lambda _positions: True)
    session = Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        str(tmp_path / "rollout.jsonl"),
        str(tmp_path),
    )
    terminal = FakeTerminal(screen_text=f"\u203a {draft}\n\n  ? for shortcuts")
    context = support_controls.control_context(session, terminal.plugin(), lead_active=True)
    InterruptHandler(HarnessRuntimeConfig("codex", tmp_path / "codex-home"))(
        control_models.Interrupt(session.session_id, control_state_values.PRIMARY_REQUEST),
        replace(context, queued_prompt="next prompt"),
    )
    assert tuple(key for _window, key in terminal.keys) == keys
