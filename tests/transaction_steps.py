# Copyright (c) 2026 Zhambyl Yermagambet
"""Count the SQLite steps and the write transactions of one read of a store."""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable, Iterator

    import pytest

    from core.work_queue import WorkKind
    from repository.impl.sqlite.connection import SqliteDatabase

STEP_GROUP = 100


class TransactionSteps:
    """Count the SQLite steps, in groups, and the write transactions of each counted read."""

    def __init__(self, database: SqliteDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
        """Count each later read and write transaction of the store."""
        self.database = database
        self.steps = 0
        self.writes = 0
        self._read = database.read
        self._write = database.write
        monkeypatch.setattr(database, "read", self._counted_read)
        monkeypatch.setattr(database, "write", self._counted_write)

    def count[ReadResult](self, read: Callable[[SqliteDatabase], ReadResult]) -> ReadResult:
        """Run one read and count only its steps and writes.

        Returns:
            The result of the read.

        """
        self.steps = 0
        self.writes = 0
        read_result = read(self.database)
        self.steps = max(self.steps, 1)
        return read_result

    @contextlib.contextmanager
    def _counted_read(self) -> Iterator[sqlite3.Connection]:
        with self._read() as connection, contextlib.ExitStack() as cleanup:
            self._watch(connection, cleanup)
            yield connection

    @contextlib.contextmanager
    def _counted_write(self, *work_kinds: WorkKind, notify_readers: bool = True) -> Iterator[sqlite3.Connection]:
        self.writes += 1
        with self._write(*work_kinds, notify_readers=notify_readers) as connection, contextlib.ExitStack() as cleanup:
            self._watch(connection, cleanup)
            yield connection

    def _watch(self, connection: sqlite3.Connection, cleanup: contextlib.ExitStack[bool | None]) -> None:
        connection.set_progress_handler(self._step, STEP_GROUP)
        cleanup.callback(connection.set_progress_handler, None, STEP_GROUP)

    def _step(self) -> int:
        self.steps += 1
        return 0
