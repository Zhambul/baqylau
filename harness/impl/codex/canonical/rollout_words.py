# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the words that a rollout line has as they are.

Codex writes a rollout line as JSON text, and the model writes a command in a
call as JSON or JavaScript text. These writers write ASCII letters, digits and
`_` as they are. So a line that has a text, for example a command, a call id
or a process id, has each word of that text. A byte search for a word then
finds the candidate lines, and only these lines need a parse.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable

TEXT_ENCODING = "utf-8"
WORD = re.compile(r"[A-Za-z0-9_]+")
# A search goes through the bytes once for each byte string. With more byte
# strings, a parse of each line costs less.
MAX_SEARCH_WORDS = 8


def common_words(texts: Iterable[str]) -> tuple[bytes, ...]:
    """Find the words that all the texts have, the longest first.

    Returns:
        The words as bytes. No texts give no words.

    """
    word_sets = [set(WORD.findall(text)) for text in texts]
    common = set.intersection(*word_sets) if word_sets else set()
    longest_first = sorted(sorted(common), key=len, reverse=True)
    return tuple(word.encode(TEXT_ENCODING) for word in longest_first)


def longest_word(text: str) -> bytes:
    """Find the longest word of a text.

    Returns:
        The word as bytes. A text with no word gives the empty byte string,
        which each line has.

    """
    words = common_words((text,))
    return words[0] if words else b""


def search_words(words: Collection[bytes]) -> set[bytes]:
    """Get the byte strings that find each line with one of the words.

    Returns:
        The words, or only the empty byte string, which each line has, when
        the words are too many for a fast search.

    """
    return set(words) if len(words) <= MAX_SEARCH_WORDS else {b""}
