# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the parent of each live process between reads of the process table.

psutil reads the parent of one process with one system call. On a busy
machine with 2,500 processes, a read of every parent took 130 ms of the
engine thread, about once each second.
"""

from __future__ import annotations

import math
import time
from threading import Lock
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

# After a longer pause between reads, a process id can belong to a new process.
STALE_SECONDS = 10.0


class ParentTable:
    """Read the parent of a new process one time, and again only when that parent is gone.

    A parent changes only when it exits; then its children move to launchd.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start with no known parent."""
        self._clock = clock
        self._lock = Lock()
        self._parents: Mapping[int, int] = {}
        self._read_at = -math.inf

    def parents(self) -> Mapping[int, int]:
        """Return the parent of each live process.

        Returns:
            The parent process id of each live process id that could be read.

        """
        with self._lock:
            now = self._clock()
            if now - self._read_at >= STALE_SECONDS:
                self._parents = {}
            self._parents = self._live_parents(psutil.pids())
            self._read_at = now
            return self._parents

    def _live_parents(self, live: Sequence[int]) -> Mapping[int, int]:
        alive = set(live)
        parents: dict[int, int] = {}
        for process_id in live:
            parent_id = self._parents.get(process_id)
            if parent_id is None or parent_id not in alive:
                parent_id = _parent(process_id)
            if parent_id is not None:
                parents[process_id] = parent_id
        return parents


def _parent(process_id: int) -> int | None:
    try:
        return psutil.Process(process_id).ppid()
    except (psutil.Error, OSError, SystemError):
        return None
