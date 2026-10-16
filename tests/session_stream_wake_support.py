# Copyright (c) 2026 Zhambyl Yermagambet
"""Write session data from a worker thread, as the engine does, and count the reads of a session stream."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from api.sessiondata import stream_session_frames, stream_session_models
from core.change_signal import ChangeSignal
from repository.contract.session_data import SessionDataChanges, SessionDelta
from repository.impl.sqlite import connection, databases, session_data
from tests import sqlite_domain_dependencies as domain_dependencies, sqlite_test_migrations

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from pathlib import Path

SESSION = sqlite_test_migrations.SESSION
SessionId = domain_dependencies.domain_ids.SessionId
OTHER_SESSION = SessionId("session-two")
FRAME_WAIT_SECONDS = 2


class CountingStore(session_data.SqliteSessionDataRepository):
    """Count the delta reads of the session streams."""

    def __init__(self, sqlite_database: connection.SqliteDatabase) -> None:
        """Start with no read."""
        super().__init__(sqlite_database)
        self.reads = 0

    def delta(self, session_id: SessionId, cursor: int, entry_cursor: int | None = None) -> SessionDelta:
        """Count one read, then read.

        Returns:
            The delta.

        """
        self.reads += 1
        return super().delta(session_id, cursor, entry_cursor)


@dataclass(frozen=True)
class StreamWriter:
    """Commit session entries and other data, and open pane streams of the session."""

    database: connection.SqliteDatabase
    store: CountingStore
    signal: ChangeSignal

    async def entry(self, session_id: SessionId, entry_id: str, cursor: int) -> None:
        """Commit one entry of a session."""
        entry = sqlite_test_migrations.an_entry(entry_id)
        changes = SessionDataChanges(entries=(replace(entry, session_id=session_id),))
        await asyncio.to_thread(self.store.apply, session_id, changes, cursor)

    async def commits_elsewhere(self, cursor: int) -> None:
        """Commit an entry of another session, and data that no session read model shows."""
        await self.entry(OTHER_SESSION, "other-one", cursor)
        await asyncio.to_thread(self._other_data)

    async def next_change(self, frames: AsyncGenerator[str], entry_id: str, cursor: int) -> str:
        """Commit one entry of the session, and wait for its frame.

        Returns:
            The frame.

        """
        await self.entry(SESSION, entry_id, cursor)
        return await asyncio.wait_for(anext(frames), FRAME_WAIT_SECONDS)

    async def first_frame(self, cursor: int) -> str:
        """Connect at a cursor, as a reconnect does, and read the first frame.

        Returns:
            The frame.

        """
        frames = self.follow(cursor)
        async with contextlib.aclosing(frames):
            return await asyncio.wait_for(anext(frames), FRAME_WAIT_SECONDS)

    def follow(self, cursor: int) -> AsyncGenerator[str]:
        """Open a pane stream of the session at a cursor.

        Returns:
            The stream frames.

        """
        position = stream_session_models.SessionStreamPosition(cursor)
        return stream_session_frames.session_frame_loop(self.store, SESSION, position, None, change_signal=self.signal)

    def _other_data(self) -> None:
        with self.database.write() as write_connection:
            write_connection.execute("UPDATE schema_version SET applied_at=1 WHERE id=1")


def stream_writer(tmp_path: Path) -> StreamWriter:
    """Make a store whose commits notify one change signal.

    Returns:
        The writer.

    """
    database = databases.main_database(str(tmp_path / "main.db"))
    database.changes = ChangeSignal()
    return StreamWriter(database, CountingStore(database), database.changes)
