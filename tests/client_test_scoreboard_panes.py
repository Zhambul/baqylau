# Copyright (c) 2026 Zhambyl Yermagambet
"""Make a test pane with a scoreboard screen, and run the scoreboard client."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess  # noqa: S404 -- Run the scoreboard client as a child process.
import sys
from typing import TYPE_CHECKING

from core import clients
from tests import client_test_scoreboards as scoreboards, test_client_loading

if TYPE_CHECKING:
    import socket
    from collections.abc import Iterator

    import pytest

SESSION = "session-scoreboards"
COMMAND_COUNT = 7
COMMAND_TEXT = f"{COMMAND_COUNT} cmds"
LEAD = "lead"
WIDE = 100
ACTIVE_SECONDS = 5.0
CLIENT_SECONDS = 10
# The terminal side that the test reads, and the scoreboard client.
type Client = tuple[int, subprocess.Popen[bytes]]
EMPTY_REFRESH_SECONDS = test_client_loading.load_shared("_extension_sections").EMPTY_REFRESH_SECONDS


class NoSections:
    """Give a view no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()

    def refresh_in(self) -> float:
        """Return the wait of a view with no section.

        Returns:
            The seconds until the sections are old.

        """
        return EMPTY_REFRESH_SECONDS


def snapshot(session_id: str = SESSION, **statistics: object) -> dict[str, object]:
    """Build a session snapshot whose lead has the statistics.

    Returns:
        The snapshot document.

    """
    return {
        "cursor": 1,
        "session": {"session_id": session_id, "lead_actor_id": LEAD},
        "actors": [{"actor_id": LEAD, "statistics": statistics}],
    }


def scoreboard_pane(monkeypatch: pytest.MonkeyPatch, alarms: list[float] | None = None) -> object:
    """Make a listening pane of a session with seven commands.

    Returns:
        The pane.

    """
    monkeypatch.setenv("COLUMNS", str(WIDE))
    pane_type = test_client_loading.load_shared("_pane").Pane
    recorded = [] if alarms is None else alarms
    pane = pane_type(SESSION, lambda _kind: NoSections(), recorded.append)
    pane.model.apply_snapshot(snapshot(shell_command_count=COMMAND_COUNT, active_seconds=ACTIVE_SECONDS))
    pane.scoreboards.listen(scoreboards.socket_path(SESSION))
    return pane


@contextlib.contextmanager
def sent_screen(pane: object) -> Iterator[tuple[int, socket.socket]]:
    """Send a pseudo-terminal to the pane, as a scoreboard client does, and wait for its screen.

    Yields:
        The terminal side that the test reads, and the connection.

    """
    reader, writer = scoreboards.pseudo_terminal()
    connection = scoreboards.send_terminal(SESSION, writer)
    os.close(writer)
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(os.close, reader)
        cleanup.callback(connection.close)
        assert scoreboards.wait_for(lambda: has_screen(pane))
        yield reader, connection


def start_client(cleanup: contextlib.ExitStack, directory: str) -> Client:
    """Run the scoreboard client of the session as its window runs it, on a new terminal, until the cleanup.

    Returns:
        The terminal side that the test reads, and the client.

    """
    terminal = scoreboards.pseudo_terminal()
    cleanup.callback(os.close, terminal[0])
    cleanup.callback(os.close, terminal[1])
    client = subprocess.Popen(  # noqa: S603 -- Run the fixed scoreboard client without a shell.
        [sys.executable, "-I", "-S", clients.path("terminal_scoreboard.py"), SESSION],
        stdin=subprocess.DEVNULL,
        stdout=terminal[1],
        stderr=subprocess.DEVNULL,
        env={"TMPDIR": directory},
    )
    cleanup.callback(client.wait, CLIENT_SECONDS)
    cleanup.callback(client.terminate)
    return terminal[0], client


@contextlib.contextmanager
def input_signal(pane: object) -> Iterator[None]:
    """Give SIGIO to the pane while the block runs, as the pane program does.

    Yields:
        Nothing.

    """
    previous = signal.signal(signal.SIGIO, pane.received)  # type: ignore[attr-defined]
    try:
        yield
    finally:
        signal.signal(signal.SIGIO, previous)


def has_screen(pane: object) -> bool:
    """Read the scoreboard connections of the pane, and tell whether a screen has its terminal.

    Returns:
        True if the pane has a scoreboard terminal.

    """
    pane.received()  # type: ignore[attr-defined]
    return any(screen.terminal for screen in pane.scoreboards.screens)  # type: ignore[attr-defined]
