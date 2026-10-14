# Copyright (c) 2026 Zhambyl Yermagambet
"""Build a session read model with a large feed, and count the SQLite steps of its reads."""

from __future__ import annotations

import contextlib
import sqlite3
from typing import TYPE_CHECKING

from repository.contract import session_data as session_data_contract
from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.session_data import SqliteSessionDataRepository
from tests import canonical_sessiondata_api_values as api_values

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    import pytest

type EntryRow = tuple[int, str, str, str, float | None]
STEP_GROUP = 100
NEWEST_TIME = 5_000.0
ENTRY_SQL = (
    "INSERT INTO session_entries(commit_cursor, position, entry_id, session_id, entry_type, actor_id, "
    "occurred_at, payload) VALUES (?, 0, ?, ?, 'message', ?, ?, '{}')"
)


def feed_store(path: Path, feed_rows: int) -> SqliteSessionDataRepository:
    """Store one running session with a feed of plain rows.

    Returns:
        The read model.

    """
    repository = SqliteSessionDataRepository(main_database(str(path)))
    repository.apply(api_values.SESSION, session_data_contract.SessionDataChanges(
        session=api_values.FACTS, actors=(api_values.ACTOR,),
    ), 1)
    with contextlib.closing(sqlite3.connect(path)) as connection:
        connection.executemany(ENTRY_SQL, (_entry(index, feed_rows) for index in range(feed_rows)))
        connection.commit()
    return repository


def add_entry(path: Path, commit_cursor: int, occurred_at: float | None) -> None:
    """Add one feed row to the session."""
    with contextlib.closing(sqlite3.connect(path)) as connection:
        connection.execute(ENTRY_SQL, _row(commit_cursor, f"late-{commit_cursor}", occurred_at))
        connection.commit()


class StepCounter:
    """Count the SQLite steps of the reads of one read model."""

    def __init__(self, repository: SqliteSessionDataRepository, monkeypatch: pytest.MonkeyPatch) -> None:
        """Count each later read of the read model."""
        self.repository = repository
        self._read = repository.sqlite_database.read
        self._steps = 0
        monkeypatch.setattr(repository.sqlite_database, "read", self._counted_read)

    def steps(self, read: Callable[[SqliteSessionDataRepository], object]) -> int:
        """Count the steps of one read.

        Returns:
            The steps, in groups of `STEP_GROUP`, and at least 1.

        """
        self._steps = 0
        read(self.repository)
        return max(self._steps, 1)

    @contextlib.contextmanager
    def _counted_read(self) -> Iterator[sqlite3.Connection]:
        with self._read() as connection, contextlib.ExitStack() as cleanup:
            connection.set_progress_handler(self._step, STEP_GROUP)
            cleanup.callback(connection.set_progress_handler, None, STEP_GROUP)
            yield connection

    def _step(self) -> int:
        self._steps += 1
        return 0


def _entry(index: int, feed_rows: int) -> EntryRow:
    # The newest time is not on the newest row, as with a late transcript record.
    occurred_at = NEWEST_TIME if index == feed_rows // 2 else 1_000.0 + index % 100
    return _row(index + 2, f"entry-{index}", occurred_at)


def _row(commit_cursor: int, entry_id: str, occurred_at: float | None) -> EntryRow:
    return commit_cursor, entry_id, api_values.SESSION_ID_TEXT, str(api_values.LEAD), occurred_at
