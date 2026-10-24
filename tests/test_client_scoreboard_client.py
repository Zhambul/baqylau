# Copyright (c) 2026 Zhambyl Yermagambet
"""The scoreboard client sends its terminal to the pane process of its session, and waits for its end.

Each scoreboard window ran a full pane process: its own model, its own daemon
stream, about 25 MB. The window now runs a small client. The mirror pane
process of the session paints the scoreboard on the terminal that the client
sends.
"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import time
from typing import TYPE_CHECKING

import pytest

from tests import client_test_scoreboard_panes as panes, client_test_scoreboards as scoreboards, test_client_loading

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Iterator

PROCESS_SECONDS = 10
SHORT_CONNECT_SECONDS = 0.2
# The client tries again while the pane process starts.
LATE_LISTEN_SECONDS = 0.5
PAINTED = "painted by the pane"
# The terminal side that the test reads, the client, and the connection that the pane accepted.
type Accepted = tuple[int, subprocess.Popen[bytes], socket.socket]


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


@contextlib.contextmanager
def _client(directory: str) -> Iterator[Accepted]:
    """Start the client on a new terminal, and accept its connection, as the pane process does.

    Yields:
        The terminal side that the test reads, the client, and its connection.

    """
    with contextlib.ExitStack() as cleanup:
        listener = cleanup.enter_context(_listener())
        reader, client = panes.start_client(cleanup, directory)
        connection = cleanup.enter_context(listener.accept()[0])
        connection.settimeout(PROCESS_SECONDS)
        yield reader, client, connection


def _listener() -> socket.socket:
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(scoreboards.socket_path(panes.SESSION))
    listener.listen(1)
    listener.settimeout(PROCESS_SECONDS)
    return listener


def test_client_sends_its_terminal(directory: str) -> None:
    """The pane gets the terminal of the client with the first byte, and paints there."""
    with _client(directory) as (reader, _process, connection):
        message = socket.recv_fds(connection, 1, 1)
        os.write(message[1][0], PAINTED.encode())
        os.close(message[1][0])
        painted = scoreboards.read_until(reader, PAINTED)

    assert message[0] == scoreboards.TERMINAL_BYTE
    assert PAINTED in painted


def test_client_resizes_and_stops_at_the_end(directory: str) -> None:
    """The client sends a byte for each resize, and it stops when the pane process closes the connection."""
    with _client(directory) as (_reader, client, connection):
        socket.recv_fds(connection, 1, 1)
        client.send_signal(signal.SIGWINCH)
        resize = connection.recv(1)
        connection.close()
        exit_code = client.wait(PROCESS_SECONDS)

    assert resize == scoreboards.TERMINAL_BYTE
    assert exit_code == 0


@pytest.mark.usefixtures("directory")
def test_client_stops_when_no_pane_answers(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A client with no pane process stops after a short time, with a message: then its window closes."""
    client = test_client_loading.load_shared("terminal_scoreboard")
    monkeypatch.setattr(client, "CONNECT_SECONDS", SHORT_CONNECT_SECONDS)

    with pytest.raises(SystemExit) as stopped:
        client.main([panes.SESSION])

    assert stopped.value.code == client.NOT_RUNNING
    assert not capsys.readouterr().out


def test_client_waits_for_the_pane_to_listen(directory: str) -> None:
    """A client that starts before the pane listens connects when the pane listens."""
    with contextlib.ExitStack() as cleanup:
        _reader, client = panes.start_client(cleanup, directory)
        time.sleep(LATE_LISTEN_SECONDS)
        with _listener() as listener:
            listener.accept()[0].close()
        exit_code = client.wait(PROCESS_SECONDS)

    assert exit_code == 0
