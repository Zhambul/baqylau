# Copyright (c) 2026 Zhambyl Yermagambet
"""A Claude control types into the composer only when the composer is empty.

A paste of a command and Enter go in after the draft, and Claude Code gets
both as one prompt: "half a message/model opus". The sessions run with
--dangerously-skip-permissions, so the model acts on that prompt, and the
control answered "acknowledged", so the service recorded a model change that
did not happen. The rule is in the one delivery path (`tui.type_command`),
so each control gets it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain import attention, event_work, ids as domain_ids
from harness.impl.claude_code.controls import askdialog
from harness.models import controls as control_models
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import (
    control_basic_support,
    control_driver_support,
    control_state_values,
    support_controls,
    vocabulary as fixture,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

DRAFT = "half a message"
DRAFT_REFUSAL = "the Claude composer has a draft, so {} was not typed. Send or clear the draft, then try again"
QUESTION_SCREEN = "Which parser?\n\u276f 1. Option A\n  2. Option B\n  3. Chat about this"
QUESTION_ID = domain_ids.AttentionId("question-1")
QUESTION = event_work.QuestionAsked(
    QUESTION_ID,
    (attention.AttentionPrompt(
        prompt_id=domain_ids.QuestionId("q1"),
        title="Parser",
        prompt="Which parser?",
        multiple=False,
        choices=(attention.AttentionChoice("Option A"), attention.AttentionChoice("Option B")),
    ),),
)


@pytest.fixture(autouse=True)
def _no_clipboard_and_no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.has_image", bool)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)


class _ChatChosen:
    """Close the question with "Chat about this": the composer shows the draft again."""

    def __init__(self, terminal: FakeTerminal) -> None:
        """Keep the terminal that shows the composer after the dialog."""
        self.terminal = terminal

    def __call__(self, _driver: object, _window_id: object, _request: object) -> None:
        """Show the composer with the draft that Claude Code kept."""
        self.terminal.screen_text = support_controls.claude_composer_screen(DRAFT)


def _session(tmp_path: Path) -> Session:
    source = control_basic_support.session_event_source(tmp_path)
    source.write_text("", encoding=fixture.TEXT_ENCODING)
    return Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        control_basic_support.source_name(source),
        str(tmp_path),
    )


def _typed(terminal: FakeTerminal) -> list[str]:
    return [text for _window, text, _mode in (*terminal.inserted, *terminal.submitted)]


@pytest.mark.parametrize(
    ("request_of", "command"),
    [
        (lambda session: control_models.SelectModel(session.session_id, control_state_values.PRIMARY_REQUEST, "opus"),
         "/model"),
        (lambda session: control_models.SelectEffort(session.session_id, control_state_values.PRIMARY_REQUEST, "high"),
         "/effort"),
        (lambda session: control_models.Compact(session.session_id, control_state_values.PRIMARY_REQUEST), "/compact"),
        (lambda session: control_models.OpenRewind(session.session_id, control_state_values.PRIMARY_REQUEST),
         "/rewind"),
        (lambda session: control_models.ApplyRewind(
            session.session_id, control_state_values.PRIMARY_REQUEST,
            domain_ids.MessageId("message-1"), "first prompt", 0, "conversation",
        ), "/rewind"),
    ],
    ids=["model", "effort", "compact", "open-rewind", "apply-rewind"],
)
def test_command_with_a_draft_is_rejected(
    tmp_path: Path,
    request_of: Callable[[Session], control_models.ControlRequest],
    command: str,
) -> None:
    """Type nothing, press no key, and give the reason.

    Before, the command went in after the draft. The rewind pressed ctrl+u
    and ctrl+k first, which deleted a draft of one line and joined a longer
    draft to "/rewind".
    """
    session = _session(tmp_path)
    terminal = FakeTerminal(screen_text=support_controls.claude_composer_screen(DRAFT))

    outcome = control_driver_support.controller(CLAUDE_CODE_HARNESS).execute(
        request_of(session), support_controls.control_context(session, terminal.plugin()),
    )

    assert isinstance(outcome, control_models.ControlResult)
    assert outcome.status == fixture.REJECTED
    assert outcome.reason == DRAFT_REFUSAL.format(f"the {command} command")
    assert _typed(terminal) == []
    assert terminal.keys == []


def test_command_in_an_empty_composer_is_typed(tmp_path: Path) -> None:
    """Type the command when the composer is empty."""
    session = _session(tmp_path)
    terminal = FakeTerminal(screen_text=support_controls.claude_composer_screen(""))

    outcome = control_driver_support.controller(CLAUDE_CODE_HARNESS).execute(
        control_models.Compact(session.session_id, control_state_values.PRIMARY_REQUEST),
        support_controls.control_context(session, terminal.plugin()),
    )

    assert outcome.status == fixture.ACKNOWLEDGED
    assert _typed(terminal) == ["/compact"]


def test_chat_about_this_with_a_draft(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Close the question, and do not type the discussion after the draft.

    Claude Code keeps the draft while a question dialog is open. After the
    dialog closes, the draft comes back, so the discussion would join it.
    The draft is not the discussion's to clear, so the control refuses.
    """
    session = _session(tmp_path)
    terminal = FakeTerminal(screen_text=QUESTION_SCREEN)
    monkeypatch.setattr(askdialog, "drive", _ChatChosen(terminal))
    request = control_models.AnswerQuestion(
        session.session_id, control_state_values.PRIMARY_REQUEST, QUESTION_ID,
        control_models.AnswerDecision.DISCUSS, None, "Tell me more about option B",
    )

    outcome = control_driver_support.controller(CLAUDE_CODE_HARNESS).execute(
        request, support_controls.control_context(session, terminal.plugin(), pending_attention=QUESTION),
    )

    assert isinstance(outcome, control_models.ControlResult)
    assert outcome.reason == DRAFT_REFUSAL.format("the message")
    assert _typed(terminal) == []
