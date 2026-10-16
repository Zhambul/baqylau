# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the first rollout line that calls a shell command."""

from __future__ import annotations

import re

from pydantic import ValidationError

from harness import file_lines
from harness.impl.codex.canonical import record_actor_records, record_tool_records, rollout
from harness.impl.codex.canonical.translator_tool_paths import read_skill_name

TEXT_ENCODING = "utf-8"
# A writer of JSON or JavaScript text writes these characters as they are.
COMMAND_WORD = re.compile(r"[A-Za-z0-9_]+")


def first_command_position(source_path: str, end_position: int, command_texts: set[str]) -> int | None:
    """Find the first line before a position that calls one of the command texts.

    Codex writes the call, and the model writes the command in it, as JSON or
    JavaScript text. These writers write ASCII letters, digits and `_` as they
    are. So the line of a call has each word that all the command texts have,
    and a byte search finds the candidate lines. Before the first call, no call
    of the command waits, and the lines there change no later wait.

    Returns:
        The position of that line, zero when the texts have no common word, or
        None when no line before the position calls a command text.

    """
    words = _common_words(command_texts)
    if not words:
        return 0
    for line in file_lines.lines_with(source_path, words[:1], end_position):
        has_words = all(word in line.content for word in words)
        if has_words and _calls_command(line.content, command_texts):
            return line.position
    return None


def _common_words(command_texts: set[str]) -> tuple[bytes, ...]:
    """Find the words that all the command texts have, the longest first.

    Returns:
        The words as bytes.

    """
    word_sets = [set(COMMAND_WORD.findall(text)) for text in command_texts]
    common = set.intersection(*word_sets) if word_sets else set()
    longest_first = sorted(sorted(common), key=len, reverse=True)
    return tuple(word.encode(TEXT_ENCODING) for word in longest_first)


def _calls_command(line: bytes, command_texts: set[str]) -> bool:
    try:
        record = rollout.parse_line(line.decode(TEXT_ENCODING))
    except (UnicodeDecodeError, ValidationError):
        return False
    actions = record.actions if isinstance(record, record_actor_records.ToolBatchRecord) else (record,)
    return any(
        isinstance(action, record_tool_records.ExecRecord)
        and action.cmd in command_texts
        and read_skill_name(action.cmd) is None
        for action in actions
    )
