# Copyright (c) 2026 Zhambyl Yermagambet
"""One terminal operation at a time for each session."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from _thread import LockType
    from collections.abc import Iterator

    from domain.ids import SessionId


class SessionTerminalGate:
    """Represent session terminal gate."""

    def __init__(self) -> None:
        """Initialize the object."""
        self._guard = threading.Lock()
        self._locks: dict[SessionId, LockType] = {}

    @contextmanager
    def enter(self, session_id: SessionId) -> Iterator[None]:
        """Return the enter."""
        with self._lock(session_id):
            yield

    @contextmanager
    def enter_if_free(self, session_id: SessionId) -> Iterator[bool]:
        """Enter only when no terminal operation of the session runs.

        A display read uses this, so that it does not wait for a long gesture.

        Yields:
            True when the gate was entered, False when an operation holds it.

        """
        lock = self._lock(session_id)
        entered = lock.acquire(blocking=False)
        try:
            yield entered
        finally:
            if entered:
                lock.release()

    def _lock(self, session_id: SessionId) -> LockType:
        with self._guard:
            return self._locks.setdefault(session_id, threading.Lock())
