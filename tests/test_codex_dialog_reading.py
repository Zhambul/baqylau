# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the Codex dialog list, the composer and the rewind selection from the screen."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from domain.ids import WindowId
from harness.impl.codex.controls import backtrack, composer_state, modeldialog
from tests.codex_model_picker_support import FakePicker

if TYPE_CHECKING:
    from harness.contract import ComposerDriver

HISTORY = "\u203a 1. Switch to the default model\n  2. Then run the tests again\n\n\u2022 I will wait.\n"
REVERSE = "\x1b[7m"
RESET = "\x1b[0m"


class PickerUnderHistory(FakePicker):
    """Show the model picker below a past prompt that starts with a numbered list."""

    def read_text(self, window: WindowId, extent: str = "screen", *, ansi: bool = False) -> str:
        """Return the history and then the picker.

        Returns:
            The screen text.

        """
        return HISTORY + super().read_text(window, extent, ansi=ansi)


def test_picker_cursor_is_not_a_past_prompt() -> None:
    """Move to row 1 of the picker when a past numbered prompt shows above it."""
    picker = PickerUnderHistory()

    modeldialog.set_model_effort(
        cast("ComposerDriver", picker),
        WindowId("win"),
        model="gpt-6.2-sol",
        effort=None,
        sleep=lambda _seconds: None,
    )

    assert picker.chosen[0] == "gpt-6.2-sol (default)"


def test_composer_holds_text_across_paragraphs() -> None:
    """Compare the words of the composer rows, also across a blank row."""
    screen = "\u203a First part of the\n  message.\n\n  Second part.\n\n  ? for shortcuts"

    assert composer_state.holds(screen, "First part of the message.\n\nSecond part.")
    assert not composer_state.holds(screen, "First part of the message.\n\nThird part.")


def test_rewind_selection_is_the_highlight() -> None:
    """Read the selected prompt from the highlight, not from any visible prompt text."""
    screen = "\n".join((
        backtrack.TRANSCRIPT_HEADER,
        "\u203a Add the parser",
        f"{REVERSE}\u203a Write the tests{RESET}",
        f"Browsing transcript \u00b7 {backtrack.TRANSCRIPT_FOOTERS[1]}",
    ))

    assert backtrack.selected_prompt(screen, "Write the tests")
    assert not backtrack.selected_prompt(screen, "Add the parser")


def test_rewind_without_transcript_header() -> None:
    """Read the navigation footer in Codex 0.177."""
    screen = "\u203a First prompt\n  Browsing transcript · ←→/hl prompts · ↵ rewind · esc back"
    assert backtrack.transcript_open(screen)
    assert not backtrack.transcript_open("\u203a Browsing transcript · ↵ rewind")
