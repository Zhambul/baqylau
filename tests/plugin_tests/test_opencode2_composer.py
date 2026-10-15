# Copyright (c) 2026 Zhambyl Yermagambet
"""Confirm an OpenCode2 draft as the screen shows it."""

import pytest

from domain.ids import WindowId
from harness.impl.opencode2 import composer
from harness.services.terminal_driver import TerminalDriver
from tests.fake_terminal import FakeTerminal

# OpenCode2 keeps the native prompt with a space at its end.
NATIVE_PROMPT = "Use the Edit tool to\nreplace the marker. Then reply only with\nREMOVED_CONVERSATION_READY. "
# The composer after the rewind pasted the prompt (from a live run).
SCREEN = (
    "  ┃\n"
    "  ┃  Use the Edit tool to\n"
    "  ┃  replace the marker. Then reply only with\n"
    "  ┃  REMOVED_CONVERSATION_READY.\n"
    "  ┃\n"
    "  ┃  Build · DeepSeek V4.1 Flash OpenCode Go · low"
)
FOOTER = "  ┃\n  ┃  Build · DeepSeek V4.1 Flash OpenCode Go · low"
# One line that is wider than the composer of an 80 column window.
LONG_LINE = (
    "Please read the file harness/impl/opencode2/composer.py and explain how "
    "the draft is read from the screen."
)
TABLE = "Read this table:\nname\tage\nAda\t36"
TEN_LINES = "\n".join(f"Line {number} of the prompt" for number in range(10))
# Long enough for some reads of the screen.
REFUSAL_SECONDS = 0.2


def _composer(*rows: str) -> str:
    return "\n".join(("  ┃", *(f"  ┃  {row}" for row in rows), FOOTER))


def _insert(terminal: FakeTerminal, text: str) -> None:
    driver = TerminalDriver(terminal.plugin())
    composer.OpenCodeComposer().insert(driver, WindowId("1"), text)


def test_a_draft_ending_in_a_space_is_confirmed() -> None:
    """A screen shows no space at a line end, so the draft matches the prompt without it."""
    terminal = FakeTerminal(screen_text=SCREEN)

    _insert(terminal, NATIVE_PROMPT)

    assert [text for _window, text, _mode in terminal.inserted] == [NATIVE_PROMPT]


@pytest.mark.parametrize(("prompt", "screen"), [
    pytest.param(
        LONG_LINE,
        _composer(
            "Please read the file harness/impl/opencode2/composer.py and explain how",
            "the draft is read from the screen.",
        ),
        id="wrapped-line",
    ),
    pytest.param(TABLE, _composer("Read this table:", "name    age", "Ada     36"), id="tab-as-spaces"),
    pytest.param(
        TEN_LINES, _composer(*TEN_LINES.splitlines()[-6:]), id="last-rows-of-a-high-draft",
    ),
])
def test_textarea_layout_is_confirmed(prompt: str, screen: str) -> None:
    """The native textarea wraps a line, shows a tab as spaces, and shows only its last rows."""
    terminal = FakeTerminal(screen_text=screen)

    _insert(terminal, prompt)

    assert [text for _window, text, _mode in terminal.inserted] == [prompt]


def test_the_start_of_the_text_is_not_confirmed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the end of the text can be all that the textarea shows."""
    monkeypatch.setattr(composer, "CONFIRM_SECONDS", REFUSAL_SECONDS)
    terminal = FakeTerminal(screen_text=_composer(*TEN_LINES.splitlines()[:6]))

    with pytest.raises(composer.ComposerError, match="did not match"):
        _insert(terminal, TEN_LINES)
