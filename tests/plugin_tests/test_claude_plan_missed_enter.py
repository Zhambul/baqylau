# Copyright (c) 2026 Zhambyl Yermagambet
"""A plan decision presses Enter again when the newly drawn dialog missed it.

The plan comes to the application before Claude Code draws its dialog. When
the e2e waits read a session again at once after its change, the decision
came just after the dialog was drawn, and the dialog missed the Enter: "submit:
dialog still open after the decision". A dismissal had the same problem with
Escape, and it presses Escape again while the dialog is open.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.ids import WindowId
from harness.impl.claude_code.controls import plan_models, plandialog
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.control_driver_support import CursorScreenDriver

if TYPE_CHECKING:
    import pytest

APPROVE = "Yes, and bypass permissions"
# The dialog that missed the Enter stays open for all of this time.
SHORT_STEP_SECONDS = 0.1
DIALOG = f"Would you like to proceed?\n\u276f 1. {APPROVE}\n  2. Tell Claude what to change"


class MissedEnterDriver(CursorScreenDriver):
    """Miss the first Enter, like a newly drawn dialog, and close the dialog at the second."""

    def send_key(self, window: WindowId, *pressed: str) -> bool:
        """Record the keys, and close the dialog at the second Enter.

        Returns:
            True.

        """
        delivered = super().send_key(window, *pressed)
        if self.keys.count(fixture.ENTER) > 1:
            self.screen = "Working"
        return delivered


def test_a_missed_enter_is_pressed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """The decision presses Enter again while the dialog is open, and then it is complete."""
    monkeypatch.setattr(plandialog, "STEP_TIMEOUT_SECONDS", SHORT_STEP_SECONDS)
    driver = MissedEnterDriver(DIALOG, {})

    outcome = plandialog.decide(
        driver, WindowId(fixture.WINDOW_ONE_ID), fixture.ONE_TEXT, APPROVE, sleep=lambda _seconds: None,
    )

    assert outcome == plan_models.Decided(APPROVE)
    assert driver.keys == [fixture.ENTER, fixture.ENTER]
