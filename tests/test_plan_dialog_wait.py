# Copyright (c) 2026 Zhambyl Yermagambet
"""A plan control waits for Claude Code to draw the plan dialog.

The plan comes to the application from the hook and the transcript before
Claude Code draws its dialog. When the e2e waits read a session again at once
after its change, the answer to a plan came before the dialog, and the control
failed with "open: no plan dialog on screen".
"""

from unittest.mock import Mock

import pytest

from domain.ids import WindowId
from harness.impl.claude_code.controls import plandialog
from harness.impl.claude_code.controls.plan_models import PlanError

COMPOSER = "> composer"
DIALOG = "Would you like to proceed?\n\u276f 1. Yes, and bypass permissions\n  2. Tell Claude what to change"
WINDOW = WindowId("1")


def test_a_plan_control_waits_for_a_late_dialog() -> None:
    """A dialog that comes after the first read gives its options."""
    driver = Mock()
    driver.read_text.side_effect = [COMPOSER, DIALOG]

    found = plandialog.options(driver, WINDOW, sleep=lambda _seconds: None)

    assert [option.label for option in found] == ["Yes, and bypass permissions", "Tell Claude what to change"]


def test_a_dialog_that_never_comes_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no dialog in the time, the control reports the screen that it saw."""
    monkeypatch.setattr(plandialog, "STEP_TIMEOUT_SECONDS", 0)
    driver = Mock()
    driver.read_text.return_value = COMPOSER

    with pytest.raises(PlanError, match="no plan dialog on screen") as caught:
        plandialog.options(driver, WINDOW, sleep=lambda _seconds: None)

    assert caught.value.screen == COMPOSER
