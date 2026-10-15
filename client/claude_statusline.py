#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the configured Claude status line.

Existing Claude settings name this stable file. Usage now comes from Claude's
structured usage request, so this file only runs the configured status-line
command in its own place. `harness/impl/claude_code/install.py` removes this
file from the settings, so that Claude Code starts the command directly.
"""

from __future__ import annotations

import contextlib
import os
import sys


def main() -> None:
    """Replace this process with the configured command.

    The command gets the same stdin, stdout and stderr, so its output is what
    Claude Code shows, and its exit status is the status of this process. With
    no command, or a command that cannot start, the input is read and nothing
    is shown: the status line must never break.
    """
    command = sys.argv[1:]
    if command:
        with contextlib.suppress(OSError):
            os.execvp(command[0], command)  # noqa: S606 -- The person configured this command; no shell is used.
    sys.stdin.buffer.read()


if __name__ == "__main__":
    main()
