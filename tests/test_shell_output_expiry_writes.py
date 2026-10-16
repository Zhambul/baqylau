# Copyright (c) 2026 Zhambyl Yermagambet
"""Take the write lock for output expiry only when a following expired.

Each source read asks for expiry. Before, each request was a write
transaction, also when nothing had expired: 131 empty write transactions in a
replay of 298 raw events. The hook writer and the other writers waited for them.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.shell_output import SqliteShellOutputRepository
from tests import sqlite_test_migrations
from tests.transaction_steps import TransactionSteps

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from repository.impl.sqlite.connection import SqliteDatabase

CREATED_AT = 1000.0
LATER = CREATED_AT + 1


def _expire(created_before: float, database: SqliteDatabase) -> tuple[str, ...]:
    """Ask for the expiry of the followings that started before a time.

    Returns:
        The source paths of the removed followings.

    """
    removed = SqliteShellOutputRepository(database).remove_expired(created_before)
    return tuple(following.source_path for following in removed)


def test_expiry_writes_only_a_removal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A request with nothing to remove is a read; a removal is one write; the next request is a read again."""
    database = main_database(str(tmp_path / "main.db"))
    SqliteShellOutputRepository(database).save(sqlite_test_migrations.a_following())
    steps = TransactionSteps(database, monkeypatch)
    early, late = partial(_expire, CREATED_AT), partial(_expire, LATER)

    assert (steps.count(early), steps.writes) == ((), 0)
    assert (steps.count(late), steps.writes) == (("/test-data/output",), 1)
    assert (steps.count(late), steps.writes) == ((), 0)
