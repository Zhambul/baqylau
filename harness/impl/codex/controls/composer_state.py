# Copyright (c) 2026 Zhambyl Yermagambet
"""Parse the visible Codex prompt composer state."""

from harness.impl.codex.controls import dialog_screen_state
from harness.impl.codex.controls.screen_lines import footer_rows, footer_start, last_prompt_marker

EMPTY_PROMPT = "Ask Codex to do anything"
# The footer words of each Codex dialog: a command approval, a picker and a
# question. Codex 0.156 writes "enter select" in the footer of a picker.
DIALOG_FOOTS = ("to confirm", "to cancel", "enter select", dialog_screen_state.FOOT, dialog_screen_state.NOTES_FOOT)
# Codex shows a paste of more characters than this as one placeholder.
LARGE_PASTE_CHARACTERS = 1000


def empty(screen: str | None) -> bool:
    """Return whether the last visible composer is empty.

    Returns:
        Whether the last visible composer is empty.

    """
    lines = (screen or "").splitlines()
    marker = last_prompt_marker(lines)
    if marker is None:
        return False
    return EMPTY_PROMPT in " ".join(lines[marker].split())


def typed(screen: str | None) -> str | None:
    """Return text from the last visible Codex composer.

    Returns:
        Text from the last visible Codex composer, or None when it is not visible.

    """
    if not visible(screen):
        return None
    lines = (screen or "").splitlines()
    marker = last_prompt_marker(lines)
    if marker is None:
        return None
    first_line = lines[marker].lstrip()[1:].strip()
    if EMPTY_PROMPT in first_line:
        return ""
    # The draft rows go down to the footer, the last block of rows. Codex
    # keeps the blank rows between paragraphs, so a blank row is not the end.
    below = lines[marker + 1 :]
    rows = (row.strip() for row in below[: footer_start(below)])
    return "\n".join((first_line, *rows)).strip()


def visible(screen: str | None) -> bool:
    """Return whether the Codex prompt composer is on the screen.

    A dialog takes the place of the composer: a command approval, a picker or
    a question. The selected row of a dialog list starts with the same marker
    as the composer, and then a row number. A draft can start in the same
    way, for example a numbered list, and its rows can have dialog words. So
    only the footer of a dialog shows it. Enter in a dialog selects a row, so
    a control must not type there.

    Returns:
        True when the last marker row is the composer.

    """
    text = screen or ""
    if last_prompt_marker(text.splitlines()) is None:
        return False
    footer = footer_rows(text)
    return not any(foot in footer for foot in DIALOG_FOOTS)


def holds(screen: str | None, text: str) -> bool:
    """Return whether the visible composer starts with the text.

    Codex wraps a long draft over several rows, and it keeps the blank rows
    between paragraphs. So the rows do not give the exact draft back, and the
    comparison ignores the white space. Codex shows a large paste as one
    placeholder with the character count, and not as its words.

    Returns:
        True when the composer rows start with the words of the text, or with
        the placeholder of a paste of the text.

    """
    if not visible(screen):
        return False
    lines = (screen or "").splitlines()
    marker = last_prompt_marker(lines)
    if marker is None:
        return False
    words = _words_from(lines, marker)
    wanted = text.split()
    if words[: len(wanted)] == wanted:
        return True
    placeholder = f"[Pasted Content {len(text)} chars]"
    return len(text) > LARGE_PASTE_CHARACTERS and " ".join(words).startswith(placeholder)


def _words_from(lines: list[str], marker: int) -> list[str]:
    words = lines[marker].lstrip()[1:].split()
    for row in lines[marker + 1 :]:
        words.extend(row.split())
    return words
