# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a file watch does not wait on a named pipe."""

from __future__ import annotations

import os
from contextlib import closing
from threading import Event, Thread
from typing import TYPE_CHECKING

from core.input_events import InputEvents

if TYPE_CHECKING:
    from pathlib import Path

WATCH_SECONDS = 5


def test_watch_skips_a_named_pipe(tmp_path: Path) -> None:
    """Return from a file watch when an agent sends a command output to a named pipe.

    An open of a named pipe waits until a writer comes. The engine thread made
    that open, so every session stopped.
    """
    named_pipe = tmp_path / "pipe"
    os.mkfifo(named_pipe)
    watcher = InputEvents(Event().set, ())
    watcher.start()
    with closing(watcher):
        watch = Thread(target=watcher.watch_files, args=({named_pipe},), daemon=True)
        watch.start()
        watch.join(WATCH_SECONDS)
        waiting = watch.is_alive()
        if waiting:
            # Release the waiting open, so that the test can stop the watcher.
            os.close(os.open(named_pipe, os.O_WRONLY | os.O_NONBLOCK))
        assert not waiting
