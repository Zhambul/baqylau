# Copyright (c) 2026 Zhambyl Yermagambet
"""Write the bytes of one paste.

Every terminal writes the same two marks, so a text that arrives as a paste in
one terminal arrives as one paste in the other. A terminal that wraps the text
itself can add a SECOND, empty paste, and a native program that reads its own
clipboard when a paste carries nothing then puts the clipboard of the person in
the prompt.
"""

from __future__ import annotations

START = b"\x1b[200~"
END = b"\x1b[201~"


def pasted(text: str) -> bytes:
    """Return the bytes of one paste.

    A mark in the text is removed. The program reads the bytes after an end
    mark as typed keys, so a carriage return in them submits the prompt.

    Returns:
        The text between the marks of one paste.

    """
    content = text.encode("utf-8")
    # A removed mark can join two halves of a new mark.
    while START in content or END in content:
        content = content.replace(START, b"").replace(END, b"")
    return START + content + END
