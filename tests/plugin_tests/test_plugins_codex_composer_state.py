# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex composer screen parsing tests."""

import pytest

from harness.impl.codex.controls import composer_state
from tests.plugin_tests import codex_screen_support as screens

PROMPT_MARKER = "\u203a"
PLAN_PICKER_SCREEN = f"""  Implement this plan?

{PROMPT_MARKER} 1. Yes, implement this plan          Switch to Default and start coding.
  2. Yes, clear context and implement  Fresh thread. Context: 2% used.
  3. No, stay in Plan mode             Continue planning with the model.

  enter select \u00b7 esc back"""


def test_codex_plan_picker_hides_composer() -> None:
    """Verify the Codex 0.156 plan picker is not read as the composer draft.

    The selected picker row starts with the same marker as the composer line.
    """
    assert composer_state.typed(PLAN_PICKER_SCREEN) is None
    assert composer_state.typed(f"{PROMPT_MARKER} Run the tests") == "Run the tests"


QUESTION_DIALOG_SCREEN = f"""  Question 1/1
  Which scope should I check first?

{PROMPT_MARKER} 1. One provider      Check the others later.
  2. All providers

  tab to add notes | enter to submit answer | esc to interrupt"""


def test_transcript_dialog_words_keep_composer() -> None:
    """Read the draft when the transcript above the composer has dialog words.

    A dialog footer counts only below the last prompt marker. There, the
    selected row of a dialog or a picker is the last marker line.
    """
    transcript = (
        "• Press Enter to submit the form.\n"
        "  Implement this plan? Press enter select to choose.\n\n"
        f"{PROMPT_MARKER} fix the README too\n\n  ? for shortcuts"
    )
    assert composer_state.typed(transcript) == "fix the README too"
    assert composer_state.typed(QUESTION_DIALOG_SCREEN) is None
    assert composer_state.typed(PLAN_PICKER_SCREEN) is None


@pytest.mark.parametrize(
    "draft",
    [
        "1. Move the validation into its own module. 2. Add a test for the empty input.",
        "Then add a validation step that runs before the person is allowed to submit the form.",
    ],
)
def test_draft_like_a_dialog_is_the_composer(draft: str) -> None:
    """Read a draft as the composer when it starts like a dialog row or has dialog words.

    Before, a numbered draft read as the cursor row of a dialog, and "to
    submit" on a wrapped draft row read as a question footer. So the controls
    did not type, and a send after a rewind was rejected.
    """
    screen = screens.wrapped_composer(draft)

    assert composer_state.visible(screen)
    assert composer_state.holds(screen, draft)


TWO_PARAGRAPH_SCREEN = f"""• Done.

{PROMPT_MARKER} Rename the parser module to reader.

  Then update every import and run the tests.

  ? for shortcuts"""


def test_draft_paragraphs_are_read_to_the_footer() -> None:
    """Read each paragraph of the draft, and not the footer.

    Before, the read stopped at the first blank row. Codex keeps the blank
    rows between paragraphs, so the web composer got only the first
    paragraph, and a web send cleared the full terminal draft.
    """
    assert composer_state.typed(TWO_PARAGRAPH_SCREEN) == (
        "Rename the parser module to reader.\n\nThen update every import and run the tests."
    )
