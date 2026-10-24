# Copyright (c) 2026 Zhambyl Yermagambet
"""The mirror pane process paints the scoreboard on each terminal that a scoreboard client sends.

A session had two pane processes: the mirror and the scoreboard, each with its
own model and its own daemon stream. The scoreboard used about 25 MB. Now one
process serves both views (tests/test_client_pane_one_stream.py).
"""

from __future__ import annotations

import contextlib
import os
import signal
from typing import TYPE_CHECKING

import pytest

from tests import client_test_scoreboard_panes as panes, client_test_scoreboards as scoreboards

if TYPE_CHECKING:
    from collections.abc import Iterator

PROCESS_SECONDS = 10


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket and the lock of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


@contextlib.contextmanager
def _client_screen(pane: object, directory: str) -> Iterator[panes.Client]:
    """Run the scoreboard client for the pane, and wait for the first scoreboard picture.

    Yields:
        The terminal side that the test reads, and the client.

    """
    with contextlib.ExitStack() as cleanup:
        cleanup.enter_context(panes.input_signal(pane))
        reader, client = panes.start_client(cleanup, directory)
        assert panes.COMMAND_TEXT in scoreboards.read_until(reader, panes.COMMAND_TEXT)
        yield reader, client


def test_pane_paints_the_scoreboard_of_the_client(
    monkeypatch: pytest.MonkeyPatch, directory: str, capsys: pytest.CaptureFixture[str],
) -> None:
    """The client sends its terminal, and the pane paints the scoreboard there, and not in the mirror."""
    pane = panes.scoreboard_pane(monkeypatch)
    with _client_screen(pane, directory):
        screens = len(pane.scoreboards.screens)  # type: ignore[attr-defined]

    assert screens == 1
    assert panes.COMMAND_TEXT not in capsys.readouterr().out


def test_resize_paints_the_whole_scoreboard(monkeypatch: pytest.MonkeyPatch, directory: str) -> None:
    """A resize of the scoreboard terminal paints the whole scoreboard, also when the picture is the same."""
    pane = panes.scoreboard_pane(monkeypatch)
    with _client_screen(pane, directory) as (reader, client):
        client.send_signal(signal.SIGWINCH)
        repainted = scoreboards.read_until(reader, panes.COMMAND_TEXT)

    assert repainted.startswith(scoreboards.WHOLE_PAINT)
    assert panes.COMMAND_TEXT in repainted


def test_screen_goes_when_the_client_stops(monkeypatch: pytest.MonkeyPatch, directory: str) -> None:
    """The end of the connection removes the screen: the scoreboard window is gone."""
    pane = panes.scoreboard_pane(monkeypatch)
    with _client_screen(pane, directory) as (_reader, client):
        client.terminate()
        client.wait(PROCESS_SECONDS)
        gone = scoreboards.wait_for(lambda: not pane.scoreboards.screens)  # type: ignore[attr-defined]

    assert gone


@pytest.mark.usefixtures("directory")
def test_screen_goes_at_write_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A write error (EIO) removes the screen: the terminal closed its side of the scoreboard terminal."""
    pane = panes.scoreboard_pane(monkeypatch)
    reader, writer = scoreboards.pseudo_terminal()
    with contextlib.closing(scoreboards.send_terminal(panes.SESSION, writer)):
        os.close(writer)
        assert scoreboards.wait_for(lambda: panes.has_screen(pane))
        os.close(reader)
        pane.model.apply_snapshot(panes.snapshot("another session"))  # type: ignore[attr-defined]
        pane.paint()  # type: ignore[attr-defined]

    assert not pane.scoreboards.screens  # type: ignore[attr-defined]
