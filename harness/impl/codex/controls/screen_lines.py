# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the Codex prompt marker on a screen."""

PROMPT_MARKERS = ("\u203a", "\u276f")


def last_prompt_marker(lines: list[str]) -> int | None:
    """Return the last visible prompt marker line index.

    Returns:
        The last visible prompt marker line index.

    """
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].lstrip().startswith(PROMPT_MARKERS):
            return index
    return None


def below_last_prompt(screen: str) -> str:
    """Return the screen text below the last prompt marker line.

    The selected row of a dialog or a picker starts with the prompt marker,
    and the footer of the dialog comes after that row. Transcript text is
    above the composer, so dialog words in it are not below the marker.

    Returns:
        The text below the last marker, or the full screen when no marker shows.

    """
    lines = screen.splitlines()
    marker = last_prompt_marker(lines)
    if marker is None:
        return screen
    return "\n".join(lines[marker + 1 :])
