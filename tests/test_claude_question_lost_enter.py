# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer a Claude Code question when the dialog dropped the first Enter.

In the live e2e under load (2026-11-23), the Enter on the first row of a new
question dialog was lost 3 times in about 30 runs. With a wait of 15 s, the
dialog stayed on the question, so the answer control reported "dialog did not
advance past question 1".
"""

import pytest

from domain.ids import WindowId
from harness.impl.claude_code.canonical.records import Question, QuestionOption
from harness.impl.claude_code.controls import ask_flow, screen_driver
from harness.impl.claude_code.controls.ask_models import AnswerDraft, AskContext, AskError, AskOutcome
from tests.fake_time import FakeTime

QUESTION = Question(
    question="Which colour should I use?",
    header="Colour",
    options=[QuestionOption(label="Blue"), QuestionOption(label="Green")],
)
DIALOG = (
    " \u2610 Colour\n\nWhich colour should I use?\n\n\u276f 1. Blue\n     Use blue\n  2. Green\n     Use green\n"
    "  3. Type something.\n  4. Chat about this\n\n"
    "Enter to select \u00b7 \u2191/\u2193 to navigate \u00b7 Esc to cancel\n"
)
COMPOSER = "\u276f \n"
ENTER = "enter"


class DroppingDialogDriver:
    """Show one question dialog that drops a number of Enter keys, then closes on the next one."""

    def __init__(self, dropped_enters: int) -> None:
        """Keep the number of Enter keys to drop."""
        self.dropped_enters = dropped_enters
        self.keys: list[str] = []
        self.closed = False
        self.requests: list[tuple[WindowId, str, bool]] = []

    def read_text(self, window_id: WindowId, extent: str = "screen", *, ansi: bool = False) -> str:
        """Return the dialog, or the composer after the answer.

        Returns:
            The screen text.

        """
        self.requests.append((window_id, extent, ansi))
        return COMPOSER if self.closed else DIALOG

    def send_key(self, window_id: WindowId, *keys: str) -> bool:
        """Record the keys, and close the dialog on an Enter that it does not drop.

        Returns:
            True after the terminal took the keys.

        """
        self.requests.append((window_id, ENTER, False))
        self.keys.extend(keys)
        self.closed = self.keys.count(ENTER) > self.dropped_enters
        return True

    def paste_text(self, window_id: WindowId, text: str) -> bool:
        """Refuse text: a choice needs no typed text.

        Returns:
            False for each text.

        """
        self.requests.append((window_id, text, False))
        return False


def test_a_dropped_enter_is_sent_once_more(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer the question with a second Enter when the dialog stayed on the selected row."""
    driver = DroppingDialogDriver(dropped_enters=1)

    outcome = _answer_blue(driver, monkeypatch)

    assert outcome == AskOutcome.SUBMITTED
    assert driver.keys == [ENTER, ENTER]


def test_a_dialog_that_drops_each_enter_gets_two(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send no third Enter, and report the dialog that did not move."""
    driver = DroppingDialogDriver(dropped_enters=3)

    with pytest.raises(AskError, match="did not advance past question 1"):
        _answer_blue(driver, monkeypatch)

    assert driver.keys == [ENTER, ENTER]


def _answer_blue(driver: DroppingDialogDriver, monkeypatch: pytest.MonkeyPatch) -> AskOutcome:
    clock = FakeTime()
    clock.install(monkeypatch, screen_driver)
    ask_context = AskContext(driver, WindowId("window"), clock.sleep, [QUESTION])
    return ask_flow.drive_dialog(ask_context, [AnswerDraft(selected=["Blue"])])
