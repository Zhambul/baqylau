# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the copy of one captured call's own output, and read the call's offset back from that name.

The copy is next to the copy of its shell's output (shell.py):
`baqylau/foreground/<session>/<command>.call-<offset>.out`.
"""

from __future__ import annotations

import pathlib
import re

from harness.impl.claude_code.shell import is_output_copy

COPY_SUFFIX = ".out"
CALL_COPY_NAME = re.compile(r"\.call-(\d+)\.out$")


def call_copy_path(output_path: str, call_offset: int) -> str:
    """Return the path of the copy of one captured call's own output, next to the copy of its shell's output.

    Returns:
        The path.

    """
    return f"{output_path.removesuffix(COPY_SUFFIX)}.call-{call_offset}{COPY_SUFFIX}"


def call_offset_of(path: str) -> int | None:
    """Return the place of the captured call whose own output a copy keeps.

    Returns:
        The call's offset in its command, or None for another file.

    """
    if not is_output_copy(path):
        return None
    found = CALL_COPY_NAME.search(pathlib.Path(path).name)
    return None if found is None else int(found.group(1))
