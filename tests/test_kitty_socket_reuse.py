# Copyright (c) 2026 Zhambyl Yermagambet
"""The kitty channel keeps the socket that it found while that socket exists and its Kitty runs.

The daemon searched the temporary folders at each remote-control call. A
search reads each name in the folders (2346 names in the daemon's folder), and
it took about 3 ms: the largest part of the cost of each kitty window read.
"""

import os
import socket
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil
import pytest

from terminal.impl.kitty import remote

FIRST_KITTY_PROCESS_ID = 123
SECOND_KITTY_PROCESS_ID = 456


class _Folders:
    """Keep the two search folders, count the searches, and name the stopped Kitty processes."""

    def __init__(self, folder: Path) -> None:
        self.process = folder / "process"
        self.shared = folder / "shared"
        self.process.mkdir()
        self.shared.mkdir()
        # The socket of a first Kitty, and the socket of a second Kitty in the other folder.
        self.first = self.process / f"kitty-{FIRST_KITTY_PROCESS_ID}"
        self.second = self.shared / f"kitty-{SECOND_KITTY_PROCESS_ID}"
        self.searches = 0
        self.stopped: set[int] = set()

    def search(self) -> tuple[Path, Path]:
        """Count one search.

        Returns:
            The two search folders.

        """
        self.searches += 1
        return self.process, self.shared


@pytest.fixture
def folders(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Folders]:
    """Use separate process and shared temporary folders, with no Kitty parent.

    Yields:
        The search folders.

    """
    # macOS limits Unix socket paths to 104 bytes.
    with TemporaryDirectory(prefix="kitty-test-", dir="/tmp") as folder:
        found = _Folders(Path(folder))
        monkeypatch.delenv("KITTY_LISTEN_ON", raising=False)
        monkeypatch.setattr(os, "getppid", lambda: 1)
        monkeypatch.setattr(remote, "_socket_directories", found.search)
        monkeypatch.setattr(psutil, "pid_exists", lambda process_id: process_id not in found.stopped)
        yield found


def test_remote_keeps_the_found_socket(folders: _Folders) -> None:
    """Search the folders once while the found socket exists and its Kitty runs."""
    channel = remote.KittyRemote(kitten="/unused/kitten")
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(folders.first))
        assert channel.listen == f"unix:{folders.first}"
        assert channel.listen == f"unix:{folders.first}"
    assert folders.searches == 1


def test_remote_searches_again_for_a_new_kitty(folders: _Folders) -> None:
    """Find the new Kitty when the socket of the found Kitty is gone, or when that Kitty stopped."""
    channel = remote.KittyRemote(kitten="/unused/kitten")
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(folders.first))
        assert channel.listen == f"unix:{folders.first}"
    folders.first.unlink()
    with socket.socket(socket.AF_UNIX) as replacement, socket.socket(socket.AF_UNIX) as restarted:
        replacement.bind(str(folders.second))
        assert channel.listen == f"unix:{folders.second}"
        # A Kitty that crashed keeps its socket file.
        folders.stopped.add(SECOND_KITTY_PROCESS_ID)
        restarted.bind(str(folders.first))
        assert channel.listen == f"unix:{folders.first}"
