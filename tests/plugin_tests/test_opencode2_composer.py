# Copyright (c) 2026 Zhambyl Yermagambet
"""Confirm an OpenCode2 draft as the screen shows it."""

from domain.ids import WindowId
from harness.impl.opencode2.composer import OpenCodeComposer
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


def test_a_draft_ending_in_a_space_is_confirmed() -> None:
    """A screen shows no space at a line end, so the draft matches the prompt without it."""
    terminal = FakeTerminal(screen_text=SCREEN)

    OpenCodeComposer().insert(TerminalDriver(terminal.plugin()), WindowId("1"), NATIVE_PROMPT)

    assert [text for _window, text, _mode in terminal.inserted] == [NATIVE_PROMPT]
