# Copyright (c) 2026 Zhambyl Yermagambet
"""Split Codex canonical translation."""

from __future__ import annotations

import ast
import os
import pathlib
import re
import shlex

from harness.impl.codex.canonical.translator_tool_models import (
    _NODE_READ_CWD_SUFFIX,
    _NODE_READ_FILE,
    _NODE_READ_TEMPLATE_EXPRESSION,
)

_SKILL_DIRECTORY_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SKILL_READ_WORD_COUNT = 2
MINIMUM_SKILL_PATH_PARTS = 4
SKILL_FILE_NAME = "SKILL.md"
# The characters that `shlex` can take out of a word.
_SHELL_QUOTING = str.maketrans("", "", "\"'\\")


def _node_read_path(arguments: str | None) -> str:
    source = arguments or ""
    cwd_match = _NODE_READ_CWD_SUFFIX.search(source)
    match = cwd_match or _NODE_READ_TEMPLATE_EXPRESSION.search(source) or _NODE_READ_FILE.search(source)
    if match is None:
        return ""
    try:
        path = ast.literal_eval(match.group(1))
    except (SyntaxError, ValueError):
        return ""
    found = str(path)
    return found if cwd_match is None else found.lstrip("/")


def read_skill_name(command: str) -> str | None:
    """Return the name from one direct read of a Codex skill file.

    Returns:
        Name from one direct read of a Codex skill file.

    """
    read_path = _read_path(command)
    if read_path is None:
        return None
    skill_parts = pathlib.Path(os.path.normpath(read_path)).parts
    if len(skill_parts) < MINIMUM_SKILL_PATH_PARTS:
        return None
    if skill_parts[-4:-2] != (".agents", "skills"):
        return None
    name, filename = skill_parts[-2:]
    valid_skill = filename == SKILL_FILE_NAME and _SKILL_DIRECTORY_NAME.fullmatch(name) is not None
    return name if valid_skill else None


def _read_path(command: str) -> str | None:
    """Find the path of a `cat <path>` command that can read a skill file.

    A word that `shlex` gives is in the command when the quotes and
    backslashes are not there. The split is slow, so this test comes first.

    Returns:
        The path, or None for another command.

    """
    if SKILL_FILE_NAME not in command.translate(_SHELL_QUOTING):
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    is_read = len(words) == SKILL_READ_WORD_COUNT and words[0] == "cat"
    return words[1] if is_read else None


def source_position(raw_position: str) -> int | None:
    """Read the byte position stored with a source record.

    Returns:
        The integer position, or None if the text is not an integer.

    """
    try:
        return int(raw_position)
    except ValueError:
        return None
