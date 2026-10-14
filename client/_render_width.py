# Copyright (c) 2026 Zhambyl Yermagambet
"""Measure text in terminal columns, not in code points."""

from __future__ import annotations

import re

import wcwidth

_CONTROL_SEQUENCES = re.compile(
    # A CSI sequence, an OSC, DCS, APC, PM or SOS string up to its end, or another escape.
    r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b[\]P_^X].*?(?:\x07|\x1b\\|\Z)|\x1b[ -/]*[0-~]?",
    re.DOTALL,
)
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# The line feed starts a new row, so the printed text keeps it.
_UNPRINTED = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]")


def printed_text(text: str) -> str:
    """Remove the control sequences and characters, and change each tab to spaces.

    A control sequence has no width, and it changes the terminal. A tab has
    the width of the columns to the next tab stop.

    Returns:
        The text that the terminal prints, with its line feeds.

    """
    # Most texts are one printable word, so the quick check comes first.
    if text.isprintable() or _UNPRINTED.search(text) is None:
        return text
    printed = _CONTROL_CHARACTERS.sub("", _CONTROL_SEQUENCES.sub("", text))
    return printed.expandtabs()


def text_width(text: str) -> int:
    """Count the columns of a text.

    kitty shows a character with its combining marks, an emoji with U+FE0F, a
    ZWJ sequence, a skin tone and a flag in one cell. wcwidth uses the same rules.

    Returns:
        The columns that the terminal uses for the text.

    """
    # Each ASCII character takes one column, so most text needs no lookup.
    if text.isascii():
        return len(text)
    return wcwidth.width(text, control_codes="ignore")


def cut(text: str, columns: int) -> int:
    """Find how many characters fit in the columns, and do not cut a cell in two.

    Returns:
        The length of the longest prefix that is at most `columns` wide.

    """
    if text.isascii():
        return max(0, min(len(text), columns))
    used = 0
    length = 0
    for cluster in wcwidth.iter_graphemes(text):
        used += text_width(cluster)
        if used > columns:
            return length
        length += len(cluster)
    return length


def first_cell(text: str) -> int:
    """Find the length of the characters that kitty shows in the first cell.

    Returns:
        The length of the first character with its marks, or 0 for an empty text.

    """
    return len(next(wcwidth.iter_graphemes(text), ""))
