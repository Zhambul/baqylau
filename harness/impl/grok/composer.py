# Copyright (c) 2026 Zhambyl Yermagambet
"""Read and edit the framed Grok input field."""

import time
from collections.abc import Callable
from functools import partial

from domain.ids import WindowId
from harness.contract import ComposerDriver, HarnessComposer
from harness.models.probe import TerminalInputState

POLL_SECONDS = 0.08


def cancellable(screen: str | None) -> bool:
    """Check for the native interrupt key hint.

    Returns:
        True during an active turn.

    """
    return "Ctrl+c:cancel" in (screen or "")


def visible(screen: str | None) -> bool:
    """Check that the terminal shows the input field.

    Returns:
        True if it can accept text.

    """
    return draft(screen) is not None


def empty(screen: str | None) -> bool:
    """Check that the composer is visible and contains no draft.

    Returns:
        True for an empty input field.

    """
    text = draft(screen)
    return text is not None and not text


def wait(check: Callable[[], bool], seconds: float = 4) -> bool:
    """Wait for a native screen or file update.

    Returns:
        True when the update arrives before the deadline.

    """
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(POLL_SECONDS)
    return False


def draft(screen: str | None) -> str | None:
    """Read only the bottom composer. Ignore prompt text in history.

    Returns:
        The draft, or None when a dialog owns the input.

    """
    lines = (screen or "").splitlines()
    for index in reversed(range(len(lines))):
        if not lines[index].lstrip().startswith("╰─"):
            continue
        return _rows(lines[:index])
    return None


def _rows(lines: list[str]) -> str | None:
    rows: list[str] = []
    for line in reversed(lines):
        row = line.strip()
        if not row.startswith("│"):
            break
        rows.append(row[1:].removesuffix("│").rstrip())
        if row.startswith("│ \u276f"):
            first = rows.pop().removeprefix(" \u276f")
            rows.append(first.removeprefix(" "))
            return "\n".join(reversed(rows))
    return None


class GrokComposer(HarnessComposer):
    """Keep the dashboard draft and the terminal input together."""

    def background(self, composer_driver: ComposerDriver, window_id: WindowId) -> bool:
        """Wait for Grok to enable the shortcut after the tool hook.

        Returns:
            True when the foreground command leaves the input bar.

        """
        hint = partial(self._background_hint, composer_driver, window_id)
        if not wait(partial(hint, visible=True)):
            return False
        released = partial(hint, visible=False)
        # The hint can appear before the command starts. Retry only while it stays visible.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not composer_driver.send_key(window_id, "ctrl+b"):
                return False
            if wait(released, 1):
                return True
        return False

    def deliver(self, composer_driver: ComposerDriver, window_id: WindowId, current: str, text: str) -> bool:
        """Submit a matching draft once.

        Returns:
            True if the terminal accepted the input.

        """
        if current and current == text:
            return composer_driver.send_key(window_id, "enter")
        if current:
            self.clear(composer_driver, window_id)
        return composer_driver.paste_text(window_id, text)

    def read(self, composer_driver: ComposerDriver, window_id: WindowId) -> TerminalInputState | None:
        """Read the input field.

        Returns:
            The current draft when visible.

        """
        text = draft(composer_driver.read_text(window_id))
        return None if text is None else TerminalInputState(typed_text=text, suggestion=None)

    def clear(self, composer_driver: ComposerDriver, window_id: WindowId) -> None:
        """Clear a nonempty field. Ctrl+C on an empty field interrupts Grok.

        Raises:
            RuntimeError: If the input is unavailable or stays nonempty.

        """
        text = draft(composer_driver.read_text(window_id))
        if text is not None and not text:
            return
        if (
            text
            and composer_driver.send_key(window_id, "ctrl+c")
            and wait(lambda: empty(composer_driver.read_text(window_id)))
        ):
            return
        message = "Grok could not clear the input field"
        raise RuntimeError(message)

    def insert(self, composer_driver: ComposerDriver, window_id: WindowId, text: str) -> None:
        """Paste text into the composer.

        Raises:
            RuntimeError: If the paste failed.

        """
        if not composer_driver.insert_text(window_id, text, paste=True):
            message = "Grok could not insert the draft"
            raise RuntimeError(message)

    def submit(self, composer_driver: ComposerDriver, window_id: WindowId, text: str) -> None:
        """Submit one prompt.

        Raises:
            RuntimeError: If the submission failed.

        """
        self.clear(composer_driver, window_id)
        if not composer_driver.paste_text(window_id, text):
            message = "Grok could not submit the prompt"
            raise RuntimeError(message)

    def _background_hint(self, composer_driver: ComposerDriver, window_id: WindowId, *, visible: bool) -> bool:
        screen = composer_driver.read_text(window_id)
        return bool(screen and ("Ctrl+b:" in screen) == visible)
