# Copyright (c) 2026 Zhambyl Yermagambet
"""Split SDK client implementation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable

    from sdk import state
    from sdk.client_models import SessionRef

from sdk.client_wait import wait_for

# A wait reads the session again at once after a change of the session, and at
# the latest after this time. Each value that a wait reads changes with a store
# commit, so the time only limits a missed change.
CHANGE_WAIT_SECONDS = 1.0


class _SessionSnapshotReader(Protocol):
    """Read one session snapshot."""

    def snapshot(self, session: SessionRef) -> state.SessionSnapshot:
        """Return the session snapshot."""
        ...


class _SessionChanges(Protocol):
    """Wait for a change of one session."""

    def wait_for_session_change(self, session: SessionRef, *, after_cursor: int, seconds: float) -> None:
        """Wait until the session changes after the cursor, but not longer than the time."""
        ...


class SessionWatch:
    """Represent session watch."""

    def __init__(self, sessions: _SessionSnapshotReader, session: SessionRef, changes: _SessionChanges) -> None:
        """Initialize the session watch."""
        self.sessions = sessions
        self.session = session
        self.changes = changes
        self.last_snapshot: state.SessionSnapshot | None = None

    def snapshot(self) -> state.SessionSnapshot:
        """Return snapshot.

        Returns:
            Snapshot.

        """
        self.last_snapshot = self.sessions.snapshot(self.session)
        return self.last_snapshot

    def wait[WatchResultT](
        self,
        description: str | Callable[[state.SessionSnapshot], str],
        condition: Callable[[state.SessionSnapshot], WatchResultT | None],
        *,
        timeout: float,
    ) -> WatchResultT:
        """Wait.

        Returns:
            The t.

        """
        return wait_for(
            lambda: self._wait_description(description),
            lambda: self._read_snapshot_condition(condition),
            timeout=timeout,
            interval=CHANGE_WAIT_SECONDS,
            pause=self._wait_for_change,
        )

    def _wait_for_change(self, seconds: float) -> None:
        cursor = 0 if self.last_snapshot is None else self.last_snapshot.session_data.cursor
        self.changes.wait_for_session_change(self.session, after_cursor=cursor, seconds=seconds)

    def _read_snapshot_condition[WatchResultT](
        self,
        condition: Callable[[state.SessionSnapshot], WatchResultT | None],
    ) -> WatchResultT | None:
        return condition(self.snapshot())

    def _wait_description(
        self,
        description: str | Callable[[state.SessionSnapshot], str],
    ) -> str:
        snapshot = self.last_snapshot or self.snapshot()
        return description(snapshot) if callable(description) else description
