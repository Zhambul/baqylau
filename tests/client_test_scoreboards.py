# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a pane test a scoreboard terminal: a pseudo-terminal, and a connection to the pane socket."""

from __future__ import annotations

import os
import select
import socket
import tempfile
import termios
import time
from typing import TYPE_CHECKING

from tests import test_client_loading

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    import pytest

SCOREBOARD_COLUMNS = 80
SCOREBOARD_LINES = 5
READ_BYTES = 65_536
POLL_SECONDS = 0.05
WAIT_SECONDS = 10.0
TEXT_ENCODING = "utf-8"
# The first byte that a scoreboard client sends comes with its terminal.
TERMINAL_BYTE = b"r"
# The start of a whole picture.
WHOLE_PAINT = "\x1b[?7l\x1b[H\x1b[2J\x1b[3J"


def socket_directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the handoff files of the test in a new short directory, with a new pane lock.

    A Unix socket path has at most 103 bytes on macOS, and the directory of
    `tmp_path` is longer.

    Yields:
        The directory, which the test also gives to each child process as TMPDIR.

    """
    with tempfile.TemporaryDirectory(prefix="bq-", dir="/tmp") as directory:
        monkeypatch.setattr(tempfile, "tempdir", directory)
        lock = test_client_loading.load_shared("_handoff_lock")
        monkeypatch.setattr(lock, "pane_lock", lock.PaneLock())
        yield directory


def socket_path(session_id: str) -> str:
    """Return the socket path of the pane process of a session.

    Returns:
        The socket path.

    """
    return test_client_loading.load_shared("_handoff_paths").handoff_paths.socket_path(session_id)


def pseudo_terminal(columns: int = SCOREBOARD_COLUMNS) -> tuple[int, int]:
    """Open a pseudo-terminal with the size of a scoreboard.

    Returns:
        The descriptor of the terminal side that the test reads, and of the side that a program writes.

    """
    reader, writer = os.openpty()
    termios.tcsetwinsize(writer, (SCOREBOARD_LINES, columns))
    return reader, writer


def read_until(reader: int, marker: str, seconds: float = WAIT_SECONDS) -> str:
    """Read a pseudo-terminal until the marker comes, or for at most the seconds.

    A test can stop `time.monotonic`, which the pane clock uses, so the wait
    uses another clock.

    Returns:
        The text that the terminal got.

    """
    text = ""
    deadline = time.perf_counter() + seconds
    while marker not in text and time.perf_counter() < deadline:
        ready, _, _ = select.select([reader], [], [], POLL_SECONDS)
        if ready:
            text += os.read(reader, READ_BYTES).decode(TEXT_ENCODING, "replace")
    return text


def wait_for(condition: Callable[[], bool], seconds: float = WAIT_SECONDS) -> bool:
    """Wait until the condition is true. Signal handlers run while the test waits.

    Returns:
        True if the condition became true in time.

    """
    deadline = time.perf_counter() + seconds
    while not condition() and time.perf_counter() < deadline:
        time.sleep(POLL_SECONDS)
    return condition()


def send_terminal(session_id: str, writer: int) -> socket.socket:
    """Connect to the pane socket of the session and send a terminal, as the scoreboard client does.

    Returns:
        The connection.

    """
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.connect(socket_path(session_id))
    socket.send_fds(connection, [TERMINAL_BYTE], [writer])
    return connection
