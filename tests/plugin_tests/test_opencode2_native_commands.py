# Copyright (c) 2026 Zhambyl Yermagambet
"""An OpenCode2 native command goes only into an empty composer.

The native paste goes in at the cursor, so a draft "Add a test" becomes
"Add a test/compact". The native submit treats text as a command only when
it starts with "/", so it sends all of the text to the model as a prompt. A
rewind puts the old prompt back as a draft, so "rewind, then select another
model" had this result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain import ids as domain_ids
from harness.impl.opencode2 import compact, native_selection, question_discussion, select_effort
from harness.models import controls
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import support_controls, vocabulary as fixture

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

SESSION_ID = domain_ids.SessionId("ses_draftCommand")
LEAD_ID = domain_ids.ActorId("ses_draftCommand:lead")
SHORT_WAIT_SECONDS = 0.2
DISCUSSION = "Tell me more about option B"
DISCUSSION_REQUEST = controls.AnswerQuestion(
    SESSION_ID, domain_ids.RequestId("answer-1"), domain_ids.AttentionId("que_1"),
    controls.AnswerDecision.DISCUSS, None, DISCUSSION,
)
FOOTER = "  ┃\n  ┃  Build · DeepSeek V4.1 Flash OpenCode Go · low"
# The composer after a rewind put the old prompt back.
DRAFT_SCREEN = f"  ┃\n  ┃  Add a test for the parser.\n{FOOTER}"
EMPTY_SCREEN = f"  ┃\n{FOOTER}"
DIALOG_SCREEN = "  Select variant\n  > low\n    high"
DRAFT_REFUSAL = (
    "the OpenCode2 composer has a draft, so {command} was not typed. Send or clear the draft, then try again"
)


@pytest.fixture(autouse=True)
def _short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compact, "CONFIRM_SECONDS", SHORT_WAIT_SECONDS)
    monkeypatch.setattr(native_selection, "DIALOG_SECONDS", SHORT_WAIT_SECONDS)
    monkeypatch.setattr(select_effort, "DIALOG_SECONDS", SHORT_WAIT_SECONDS)


def _context(tmp_path: Path, terminal: FakeTerminal) -> controls.ControlContext:
    log = tmp_path / f"{SESSION_ID}.jsonl"
    log.write_text("", encoding=fixture.TEXT_ENCODING)
    session = Session(SESSION_ID, LEAD_ID, str(log), str(tmp_path))
    return support_controls.control_context(session, terminal.plugin())


def _compact(context: controls.ControlContext) -> controls.ControlResult:
    return compact.CompactHandler()(controls.Compact(SESSION_ID, domain_ids.RequestId("compact-1")), context)


def _effort(context: controls.ControlContext) -> controls.ControlResult:
    return select_effort.SelectEffortHandler()(
        controls.SelectEffort(SESSION_ID, domain_ids.RequestId("effort-1"), "high"), context,
    )


@pytest.mark.parametrize(
    ("control", "command"), [(_compact, "/compact"), (_effort, "/variants")], ids=["compact", "effort"],
)
@pytest.mark.parametrize(
    ("screen", "reason"),
    [
        (DRAFT_SCREEN, DRAFT_REFUSAL),
        (DIALOG_SCREEN, "the OpenCode2 composer is not visible, so {command} was not typed"),
    ],
    ids=["draft", "dialog"],
)
def test_command_needs_an_empty_composer(
    tmp_path: Path,
    control: Callable[[controls.ControlContext], controls.ControlResult],
    command: str,
    screen: str,
    reason: str,
) -> None:
    """Refuse the command, keep the draft, and give the reason."""
    terminal = FakeTerminal(screen_text=screen)

    outcome = control(_context(tmp_path, terminal))

    assert outcome.status == fixture.REJECTED
    assert outcome.reason == reason.format(command=command)
    assert terminal.submitted == []
    assert terminal.keys == []


def test_command_goes_into_an_empty_composer(tmp_path: Path) -> None:
    """Submit the command when the composer is empty."""
    terminal = FakeTerminal(screen_text=EMPTY_SCREEN)

    _compact(_context(tmp_path, terminal))

    submitted = [text for _window, text, _mode in terminal.submitted]
    assert submitted == ["/compact"]


@pytest.mark.parametrize(
    ("screen", "typed", "reason"),
    [(DRAFT_SCREEN, (), DRAFT_REFUSAL.format(command="the discussion")), (EMPTY_SCREEN, (DISCUSSION,), None)],
    ids=["draft", "empty"],
)
def test_discussion_needs_an_empty_composer(tmp_path: Path, screen: str, typed: tuple[str, ...], reason: str) -> None:
    """Close the question, and type the discussion only into an empty composer.

    The draft comes back when the question closes. Before, the discussion
    went in after it, and the native submit sent both as one prompt.
    """
    terminal = FakeTerminal(screen_text=screen)

    outcome = question_discussion.discuss(DISCUSSION_REQUEST, _context(tmp_path, terminal))

    assert outcome.reason == reason
    assert tuple(text for _window, text, _mode in terminal.submitted) == typed
