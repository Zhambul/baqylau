# Copyright (c) 2026 Zhambyl Yermagambet
"""One daemon stream serves the mirror and the scoreboard of a session.

A session had two pane processes, and each read the snapshot and the entry
pages at each connect and kept its own stream, although the scoreboard shows
no feed item. Now the mirror process reads the session once, and the
scoreboard client asks the daemon nothing.
"""

from __future__ import annotations

import contextlib
import json
import subprocess  # noqa: S404 -- Run the mirror pane as a child process.
from typing import TYPE_CHECKING

import pytest

from core import clients
from tests import client_test_scoreboard_panes as panes, client_test_scoreboards as scoreboards

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests import client_test_servers

PROCESS_SECONDS = 10
STREAM_COMMANDS = "8 cmds"
# A stream frame: the lead ran one more command.
FRAME = json.dumps({
    "actors": [{"actor_id": panes.LEAD, "statistics": {"shell_command_count": 8}}],
})


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket and the lock of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


def test_one_stream_serves_both_views(
    daemon: client_test_servers._Capture, directory: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The mirror process reads the session once, and its stream frame reaches the scoreboard too."""
    monkeypatch.setattr(clients, "PORT_NUMBER", daemon.port)
    daemon.replies = {
        f"/sessionData/{panes.SESSION}/entries": json.dumps({"items": [], "oldest_cursor": 1}).encode(),
        f"/sessionData/{panes.SESSION}": json.dumps(panes.snapshot()).encode(),
    }
    daemon.stream = f"event: sessionData\ndata: {FRAME}\n\n"
    with contextlib.ExitStack() as cleanup:
        _start_mirror(cleanup, directory)
        reader, _client = panes.start_client(cleanup, directory)
        painted = scoreboards.read_until(reader, STREAM_COMMANDS)
        reads = [delivery.path for delivery in daemon.deliveries]

    assert STREAM_COMMANDS in painted
    assert reads.count(f"/sessionData/{panes.SESSION}") == 1
    assert sum(1 for path in reads if "/stream" in path) == 1


def _start_mirror(cleanup: contextlib.ExitStack, directory: str) -> None:
    """Run the mirror pane program until the cleanup, with its handoff files in the directory."""
    mirror = subprocess.Popen(  # noqa: S603 -- Run the fixed pane client without a shell.
        clients.command("terminal_pane.py", panes.SESSION),
        stdout=subprocess.DEVNULL,
        env={"TMPDIR": directory, "COLUMNS": "100", "LINES": "40"},
    )
    cleanup.callback(mirror.wait, PROCESS_SECONDS)
    cleanup.callback(mirror.terminate)
