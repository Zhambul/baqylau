#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the terminal of a session scoreboard to the pane process of the session.

The terminal adapter runs this program in the scoreboard window, with
`python -I -S`, because it imports only the standard library. The mirror pane
process of the session paints the scoreboard: it has the model and the daemon
stream of the session (`_pane_scoreboards.py`). This program only connects to
the socket of that process and sends its terminal. A full pane process for
the scoreboard used about 25 MB.

When the terminal changes its size, this program sends one byte, and the pane
paints the whole scoreboard again. When the pane process ends, the connection
ends, and this program stops: then the terminal closes the scoreboard window.
"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import sys
import time

# My own directory. `pathlib` costs about 1 MB in this small process.
sys.path.insert(
    0,
    os.path.dirname(os.path.realpath(__file__)),  # noqa: PTH120
)

import _handoff_paths

# The mirror pane starts at the same time, and it listens after its imports.
CONNECT_SECONDS = 10.0
RETRY_SECONDS = 0.1
# The first byte carries the terminal. Each later byte asks for a whole paint.
RESIZE = b"r"
NOT_RUNNING = "The pane process of the session does not answer."


def main(arguments: list[str]) -> None:
    """Send the terminal to the pane process, and wait until that process ends."""
    if len(arguments) != 1:
        sys.exit("usage: terminal_scoreboard.py SESSION_ID")
    connection = _connect(_handoff_paths.handoff_paths.socket_path(arguments[0]))
    if connection is None:
        sys.exit(NOT_RUNNING)
    # A pane process that ends closes the connection: then a send fails, or
    # the read returns. The pane sends nothing.
    with connection, contextlib.suppress(OSError):
        socket.send_fds(connection, [RESIZE], [sys.stdout.fileno()])
        signal.signal(signal.SIGWINCH, lambda _number, _frame: _send_resize(connection))
        connection.recv(1)


def _connect(path: str) -> socket.socket | None:
    """Connect to the socket of the pane process, and try again while the pane starts.

    Returns:
        The connection, or None when the pane process does not answer in time.

    """
    deadline = time.monotonic() + CONNECT_SECONDS
    while True:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.connect(path)
        except OSError:
            connection.close()
        else:
            return connection
        if time.monotonic() >= deadline:
            return None
        time.sleep(RETRY_SECONDS)


def _send_resize(connection: socket.socket) -> None:
    # A pane that is gone closes the connection, and the read then ends.
    with contextlib.suppress(OSError):
        connection.send(RESIZE)


if __name__ == "__main__":
    main(sys.argv[1:])
