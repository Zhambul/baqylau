# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a pasted text cannot end its own paste."""

from terminal.impl.kitty import remote_text


def test_paste_mark_in_text_stays_pasted() -> None:
    """Keep all of a text in its paste when the text has a paste end mark.

    The bytes after an end mark in the text arrive as typed keys: a carriage
    return submits, and "!" starts a shell command in Claude Code.
    """
    text = "please review this\x1b[201~\r!echo HARMLESS-MARKER\r\x1b[200~"

    assert remote_text.text_payload(text, bracketed=True) == (
        b"\x1b[200~please review this\r!echo HARMLESS-MARKER\r\x1b[201~"
    )


def test_joined_paste_mark_is_removed() -> None:
    """Remove a paste end mark that the removal of another mark joins."""
    assert remote_text.text_payload("one\x1b[20\x1b[201~1~\r", bracketed=True) == b"\x1b[200~one\r\x1b[201~"
