# Copyright (c) 2026 Zhambyl Yermagambet
"""Parse the visible Codex prompt composer state."""

from harness.impl.codex.controls import dialog_screen_rows, dialog_screen_state, plan_screen
from harness.impl.codex.controls.screen_lines import last_prompt_marker

EMPTY_PROMPT = "Ask Codex to do anything"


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
    body = [first_line]
    for line in lines[marker + 1 :]:
        if not line.strip():
            break
        body.append(line.strip())
    return "\n".join(body).strip()


def visible(screen: str | None) -> bool:
    """Return whether the Codex prompt composer is on the screen.

    A dialog takes the place of the composer: a command approval, a picker or
    a question. The selected row of a dialog list starts with the same marker
    as the composer, and then a row number. So the last marker row is the
    composer only when it has no row number and no dialog footer is below it.
    Enter in a dialog selects a row, so a control must not type there.

    Returns:
        True when the last marker row is the composer.

    """
    text = screen or ""
    lines = text.splitlines()
    marker = last_prompt_marker(lines)
    if marker is None or dialog_screen_rows.selected_row(lines[marker]):
        return False
    return not plan_screen.picker_open(text) and not dialog_screen_state.dialog_open(text)


def holds(screen: str | None, text: str) -> bool:
    """Return whether the visible composer starts with the text.

    Codex wraps a long draft over several rows, and it keeps the blank rows
    between paragraphs. So the rows do not give the exact draft back, and the
    comparison ignores the white space.

    Returns:
        True when the composer rows start with the words of the text.

    """
    if not visible(screen):
        return False
    lines = (screen or "").splitlines()
    marker = last_prompt_marker(lines)
    if marker is None:
        return False
    wanted = text.split()
    return _words_from(lines, marker)[: len(wanted)] == wanted


def _words_from(lines: list[str], marker: int) -> list[str]:
    words = lines[marker].lstrip()[1:].split()
    for row in lines[marker + 1 :]:
        words.extend(row.split())
    return words
