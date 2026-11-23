# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer each question of a Claude Code question dialog while Claude Code draws the next question.

In the live e2e under load (2026-11-23), the answer control of a tall dialog
with two questions said "acknowledged" 360 ms after it answered question 1,
and question 2 stayed open. The driver took a read without the dialog footer
as a closed dialog. Claude Code closes a dialog with more than one question
only from its review.
"""

import pytest

from domain.ids import WindowId
from harness.impl.claude_code.canonical.records import Question, QuestionOption
from harness.impl.claude_code.controls import ask_flow, screen_driver
from harness.impl.claude_code.controls.ask_models import AnswerDraft, AskContext, AskError, AskOutcome
from tests.fake_time import FakeTime

BASE = Question(
    question="Which base should I use?",
    header="Base",
    options=[QuestionOption(label="Remote base"), QuestionOption(label="Local base")],
)
SCOPE = Question(
    question="Which regression scope should I use?",
    header="Scope",
    options=[QuestionOption(label="Full regression"), QuestionOption(label="Feature only")],
)
FOOT = "Enter to select \u00b7 Tab/Arrow keys to navigate \u00b7 Esc to cancel"
BASE_SCREEN = (
    "\u2190  \u2610 Base  \u2610 Scope  \u2714 Submit  \u2192\n\nWhich base should I use?\n\n"
    f"\u276f 1. Remote base\n  2. Local base\n  3. Type something.\n  4. Chat about this\n\n{FOOT}\n"
)
SCOPE_TOP = "\u2190  \u2612 Base  \u2610 Scope  \u2714 Submit  \u2192\n\nWhich regression scope should I use?\n\n"
SCOPE_SCREEN = (
    f"{SCOPE_TOP}\u276f 1. Full regression\n  2. Feature only\n  3. Type something.\n  4. Chat about this\n\n{FOOT}\n"
)
REVIEW_SCREEN = (
    "\u2190  \u2612 Base  \u2612 Scope  \u2714 Submit  \u2192\n\nReview your answers\n\n"
    f"Ready to submit your answers?\n\n\u276f 1. Submit answers\n  2. Cancel\n\n{FOOT}\n"
)
COMPOSER = "\u276f \n"
ENTER = "enter"
ANSWERS = (AnswerDraft(selected=["Remote base"]), AnswerDraft(selected=["Full regression"]))


class RedrawingDialogDriver:
    """Go to the next screen on each Enter, and show the top of the next question for some reads before it."""

    def __init__(self, screens: tuple[str, ...], partial_reads: int) -> None:
        """Keep the screens in their order, and the number of reads without the footer."""
        self.screens = screens
        self.partial_reads = partial_reads
        self.shown = 0
        self.partial_left = 0
        self.keys: list[str] = []
        self.requests: list[tuple[WindowId, str, bool]] = []

    def read_text(self, window_id: WindowId, extent: str = "screen", *, ansi: bool = False) -> str:
        """Return the current screen, or the top of the next question while it is drawn.

        Returns:
            The screen text.

        """
        self.requests.append((window_id, extent, ansi))
        if self.partial_left:
            self.partial_left -= 1
            return SCOPE_TOP
        return self.screens[self.shown]

    def send_key(self, window_id: WindowId, *keys: str) -> bool:
        """Record the keys, and go to the next screen on Enter.

        Returns:
            True after the terminal took the keys.

        """
        self.requests.append((window_id, ENTER, False))
        self.keys.extend(keys)
        if ENTER in keys:
            self.shown = min(self.shown + 1, self.last_screen)
            self.partial_left = self.partial_reads
        return True

    @property
    def last_screen(self) -> int:
        """The index of the screen after the last answer."""
        return len(self.screens) - 1

    def paste_text(self, window_id: WindowId, text: str) -> bool:
        """Refuse text: a choice needs no typed text.

        Returns:
            False for each text.

        """
        self.requests.append((window_id, text, False))
        return False


def test_each_question_answered_during_redraw(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer question 2 and submit the review, also when 4 reads after each Enter show no footer."""
    driver = RedrawingDialogDriver((BASE_SCREEN, SCOPE_SCREEN, REVIEW_SCREEN, COMPOSER), partial_reads=4)

    outcome = _answer(driver, monkeypatch)

    assert outcome == AskOutcome.SUBMITTED
    assert driver.keys == [ENTER, ENTER, ENTER]


def test_two_questions_closed_early_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report a dialog that closed after question 1, because only its review can submit two answers."""
    driver = RedrawingDialogDriver((BASE_SCREEN, COMPOSER), partial_reads=0)

    with pytest.raises(AskError, match="no question and no review"):
        _answer(driver, monkeypatch)

    assert driver.keys == [ENTER]


def _answer(driver: RedrawingDialogDriver, monkeypatch: pytest.MonkeyPatch) -> AskOutcome:
    clock = FakeTime()
    clock.install(monkeypatch, screen_driver)
    ask_context = AskContext(driver, WindowId("window"), clock.sleep, [BASE, SCOPE])
    return ask_flow.drive_dialog(ask_context, list(ANSWERS))
