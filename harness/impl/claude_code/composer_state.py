# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the current Claude Code composer state."""

from domain.ids import WindowId
from harness.impl.claude_code import suggestion, suggestion_screen
from harness.impl.claude_code.controls.screen_protocols import ScreenDriver
from harness.models.probe import (
    TerminalInputState,
)


def read_composer_state(
    screen_driver: ScreenDriver,
    window_id: WindowId,
) -> TerminalInputState | None:
    """Read the current composer text and suggestion.

    Returns:
        The current composer state, or ``None`` when it is not readable.

    """
    screen = screen_driver.read_text(window_id, ansi=True)
    if screen is None:
        screen = screen_driver.read_text(window_id)
    if screen is None:
        return None
    if not suggestion_screen.input_box_visible(screen):
        if suggestion_screen.composer_visible(screen):
            return TerminalInputState(typed_text="", suggestion=None)
        return None
    return TerminalInputState(
        typed_text=suggestion.typed(screen) or "",
        suggestion=suggestion.parse(screen),
    )


def command_refusal(screen_driver: ScreenDriver, window_id: WindowId, text: str) -> str | None:
    """Return why a control must not type the text into the composer now.

    A draft would join the text, and the screen does not give the exact
    draft back: the read joins lines, removes blank lines and extra spaces,
    and shows a large paste as one placeholder. So a control does not clear
    the draft and put it back. It types only into an empty composer.

    Returns:
        The reason, or None when the composer is readable and empty.

    """
    state = read_composer_state(screen_driver, window_id)
    action = f"{_named(text)} was not typed"
    if state is None:
        return f"the Claude composer is not visible, so {action}"
    if state.typed_text:
        return f"the Claude composer has a draft, so {action}. Send or clear the draft, then try again"
    return None


def _named(text: str) -> str:
    """Name the text in a refusal: its slash command, or the message.

    Returns:
        The name, for example "the /model command".

    """
    if not text.startswith("/"):
        return "the message"
    command = text.split(maxsplit=1)[0]
    return f"the {command} command"
