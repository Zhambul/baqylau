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


def footer_rows(screen: str) -> str:
    """Return the footer rows below the last prompt marker line.

    The selected row of a dialog or a picker starts with the prompt marker,
    and the footer of the dialog is the last block of rows below that row.
    The composer has its draft rows below the marker, then a blank row and
    its own footer. So dialog words in a draft are not in the footer, and
    dialog words in the transcript above the marker are not in it.

    Returns:
        The last block of rows below the last marker, or of the full screen
        when no marker shows.

    """
    lines = screen.splitlines()
    marker = last_prompt_marker(lines)
    below = lines if marker is None else lines[marker + 1 :]
    footer = below[footer_start(below) :]
    return "\n".join(row for row in footer if row.strip())


def footer_start(rows: list[str]) -> int:
    """Return the index of the first row of the last block of rows.

    A block is a group of rows that are not blank. Blank rows after the last
    block are not in it.

    Returns:
        The index of the first row of the last block, or the number of rows
        when all rows are blank.

    """
    end = len(rows)
    while end > 0 and not rows[end - 1].strip():
        end -= 1
    if end == 0:
        return len(rows)
    start = end
    while start > 0 and rows[start - 1].strip():
        start -= 1
    return start
