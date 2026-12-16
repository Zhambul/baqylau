#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Send one Grok hook to the dashboard."""

from __future__ import annotations

import contextlib
import os
import sys

# My own directory. `pathlib` costs about 4 ms in a hook process.
sys.path.insert(
    0,
    os.path.dirname(os.path.realpath(__file__)),  # noqa: PTH120
)

import _daemon_post
import _http

HARNESS = "grok"


def main() -> None:
    """Run the command."""
    if os.environ.get(_http.INTERNAL_MODEL_VARIABLE):
        return
    payload = sys.stdin.buffer.read()
    reply = _daemon_post.post(
        _http.HOOK_PATH % HARNESS,
        payload,
        {
            _http.TERMINAL_WINDOW_HEADER: _http.window_id(os.environ),
            _http.CLIENT_PROCESS_HEADER: str(os.getpid()),
        },
    )
    if reply:
        sys.stdout.buffer.write(reply)


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        main()
