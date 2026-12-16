# Copyright (c) 2026 Zhambyl Yermagambet
"""Wake readers when a writer commits changed data.

Each notice names what it changed. A reader names the changes that it shows,
so that a commit wakes only the readers whose data it changed: a stream of one
session sleeps while the other sessions change.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from functools import partial
from threading import Event as ThreadEvent, Lock
from typing import TYPE_CHECKING

# A dataclass field needs the type at run time.
from domain.ids import SessionId

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@dataclass(frozen=True)
class Change:
    """Name what one notice changed.

    `sessions` names the sessions whose read model changed. It is None when every
    session can have changed: a view switch, a clear, or a notice that does not
    say. `application` is True when the application state changed.
    """

    sessions: frozenset[SessionId] | None = frozenset()
    application: bool = False
    # Drafts and queued messages do not change the feed or the session list.
    workspaces: frozenset[SessionId] = frozenset()

    def merge(self, change: Change) -> Change:
        """Join two notices into one.

        Returns:
            The notice of both changes.

        """
        application = self.application or change.application
        workspaces = self.workspaces | change.workspaces
        if self.sessions is None or change.sessions is None:
            return Change(sessions=None, application=application, workspaces=workspaces)
        return Change(self.sessions | change.sessions, application=application, workspaces=workspaces)

    def names(self, session_id: SessionId) -> bool:
        """Return whether this notice can change the read model of one session.

        Returns:
            True when the session or every session changed.

        """
        return self.sessions is None or session_id in self.sessions

    def names_a_session(self) -> bool:
        """Return whether this notice can change the read model of a session.

        Returns:
            True when one or more sessions changed.

        """
        return self.sessions is None or bool(self.sessions)


# A commit that changed only data that no session read model shows.
STORE_CHANGE = Change()
# A view switch or a clear: the read model of each session can have changed.
EVERY_SESSION = Change(sessions=None)
# A change of the application state only.
APPLICATION_CHANGE = Change(application=True)
# A notice that does not say what it changed: it wakes each reader.
EVERY_CHANGE = Change(sessions=None, application=True)

type Interest = Callable[[Change], bool]


def every_change(_change: Change) -> bool:
    """Follow each notice, also a commit that changed no session read model.

    Returns:
        True.

    """
    return True


def session_changes(session_id: SessionId) -> Interest:
    """Follow the changes of one session's read model, and the changes of every session.

    Returns:
        The interest of a reader of that session.

    """
    return partial(Change.names, session_id=session_id)


@dataclass(frozen=True)
class _Reader:
    loop: asyncio.AbstractEventLoop
    ready: asyncio.Event
    interest: Interest


@dataclass(frozen=True)
class _ThreadReader:
    ready: ThreadEvent
    interest: Interest


class ChangeSignal:
    """Combine repeated notices for each connected reader."""

    def __init__(self) -> None:
        """Create a signal with no readers."""
        self._lock = Lock()
        self._readers: set[_Reader] = set()
        self._thread_readers: set[_ThreadReader] = set()
        self._batches = 0
        self._pending: Change | None = None
        self._notices = 0

    @property
    def notices(self) -> int:
        """Count the notices so far, also the notices that wake no reader.

        A reader that keeps a value from the store can keep it while this count
        stays the same: no commit changed the store after the value was read.

        Returns:
            The number of notices.

        """
        with self._lock:
            return self._notices

    @contextlib.contextmanager
    def batch(self) -> Iterator[None]:
        """Send one notice after a group of committed changes.

        Yields:
            Control to the writer.

        """
        with self._lock:
            self._batches += 1
        try:
            yield
        finally:
            with self._lock:
                self._batches -= 1
                pending = self._pending if self._batches == 0 else None
                if pending is not None:
                    self._pending = None
            if pending is not None:
                self.publish(pending)

    @contextlib.contextmanager
    def subscribe_thread(self, interest: Interest = every_change) -> Iterator[ThreadEvent]:
        """Register a worker before its first read.

        Args:
            interest: The notices that wake the worker.

        Yields:
            The worker's change event.

        """
        reader = _ThreadReader(ThreadEvent(), interest)
        with self._lock:
            self._thread_readers.add(reader)
        try:
            yield reader.ready
        finally:
            with self._lock:
                self._thread_readers.remove(reader)

    @contextlib.contextmanager
    def subscribe(self, interest: Interest = every_change) -> Iterator[asyncio.Event]:
        """Register before the first read and release on disconnect.

        Args:
            interest: The notices that wake the reader.

        Yields:
            The reader's change event.

        """
        reader = _Reader(asyncio.get_running_loop(), asyncio.Event(), interest)
        with self._lock:
            self._readers.add(reader)
        try:
            yield reader.ready
        finally:
            with self._lock:
                self._readers.remove(reader)

    def publish(self, change: Change = EVERY_CHANGE) -> None:
        """Notify the readers of this change from the writer's thread.

        Args:
            change: What the writer changed.

        """
        with self._lock:
            self._notices += 1
            if self._batches:
                self._pending = change if self._pending is None else self._pending.merge(change)
                return
            readers = tuple(reader for reader in self._readers if reader.interest(change))
            thread_readers = tuple(reader for reader in self._thread_readers if reader.interest(change))
        for thread_reader in thread_readers:
            thread_reader.ready.set()
        for reader in readers:
            # A disconnected reader can close its loop after this snapshot.
            with contextlib.suppress(RuntimeError):
                reader.loop.call_soon_threadsafe(reader.ready.set)
