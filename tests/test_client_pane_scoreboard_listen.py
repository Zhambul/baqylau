# Copyright (c) 2026 Zhambyl Yermagambet
"""Only the mirror that holds the lock of the session gets the scoreboard terminals.

A second mirror of the session must not take the socket of the first, and a
socket file of a pane that is gone must not stop the pane that holds the lock.
"""

from __future__ import annotations

import fcntl
import stat
import types
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests import client_test_scoreboard_panes as panes, client_test_scoreboards as scoreboards, test_client_loading

if TYPE_CHECKING:
    from collections.abc import Iterator

SIGWINCH = 28
SIGALRM = 14
SIGIO = 23


class _StopError(Exception):
    """End the pane loop in the test."""


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Put the socket and the lock of the test in a new short directory.

    Yields:
        The directory.

    """
    yield from scoreboards.socket_directory(monkeypatch)


def _stop(*_arguments: object) -> bool:
    raise _StopError


def _run_until_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the pane loop up to its first connect, with no signal handler and no daemon."""
    pane_module = test_client_loading.load_shared("terminal_pane")
    monkeypatch.setattr(pane_module, "signal", types.SimpleNamespace(
        SIGWINCH=SIGWINCH, SIGALRM=SIGALRM, SIGIO=SIGIO, ITIMER_REAL=0,
        signal=lambda *_arguments: None, setitimer=lambda *_arguments: None,
    ))
    monkeypatch.setattr(test_client_loading.load_shared("_pane_connection"), "connect", _stop)
    with pytest.raises(_StopError):
        pane_module._run_pane("127.0.0.1", 1, panes.SESSION)  # noqa: SLF001 -- Run the pane loop.


@pytest.mark.usefixtures("directory")
def test_only_the_lock_holder_listens(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second mirror of the session does not take the socket of the mirror that holds the lock."""
    paths = test_client_loading.load_shared("_handoff_paths").handoff_paths
    lock_path = Path(paths.lock_path(panes.SESSION, "mirror"))
    with lock_path.open("w", encoding="utf-8") as other_mirror:
        fcntl.flock(other_mirror, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _run_until_connect(monkeypatch)

    assert not Path(scoreboards.socket_path(panes.SESSION)).exists()


@pytest.mark.usefixtures("directory")
def test_lock_holder_replaces_a_stale_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    """The mirror that holds the lock removes the socket file of a pane that is gone, and listens."""
    path = Path(scoreboards.socket_path(panes.SESSION))
    path.write_text("", encoding="utf-8")

    _run_until_connect(monkeypatch)

    assert stat.S_ISSOCK(path.stat().st_mode)
