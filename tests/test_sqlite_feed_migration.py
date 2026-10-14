# Copyright (c) 2026 Zhambyl Yermagambet
"""Upgrade a version 42 database: cover the session summaries, and release failed projection generations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.schema import MAIN_SCHEMA_VERSION

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable
    from pathlib import Path

    from repository.impl.sqlite.connection import SqliteDatabase

_GENERATION_SQL = (
    "INSERT INTO extension_projection_generations(generation, owner, history_revision, state, created_at, "
    "updated_at) VALUES(?, 'test.owner', 'default', ?, 1, 1)"
)
_CURSOR_SQL = (
    "INSERT INTO extension_projection_cursors(owner, scope, history_revision, generation, commit_cursor, "
    "updated_at) VALUES('test.owner', '{}', 'default', ?, 1, 1)"
)
_OLD_ORDER_INDEX_SQL = "CREATE INDEX index_session_entries_order ON session_entries(session_id, commit_cursor, cursor)"


def test_feed_order_index_covers_summaries(tmp_path: Path) -> None:
    """The session summaries read the newest commit cursor and time from the index alone."""
    upgraded = _upgraded(tmp_path, _old_feed_indexes)

    with upgraded.read() as connection:
        columns = [row["name"] for row in connection.execute("PRAGMA index_info(index_session_entries_order)")]
        version = connection.execute("SELECT version FROM schema_version WHERE id=1").fetchone()["version"]

    assert (columns, version) == (["session_id", "commit_cursor", "cursor", "occurred_at"], MAIN_SCHEMA_VERSION)


def test_failed_generations_lose_their_rows(tmp_path: Path) -> None:
    """A failed generation can never become live, so its cursors go; a retired generation keeps them."""
    upgraded = _upgraded(tmp_path, _two_generations)

    with upgraded.read() as connection:
        kept = [row["generation"] for row in connection.execute("SELECT generation FROM extension_projection_cursors")]

    assert kept == ["retired-one"]


def _upgraded(tmp_path: Path, old_rows: Callable[[sqlite3.Connection], None]) -> SqliteDatabase:
    database_path = str(tmp_path / "main.db")
    old_database = main_database(database_path)
    old_database.initialize()
    with old_database.write() as connection:
        old_rows(connection)
        connection.execute("UPDATE schema_version SET version=42 WHERE id=1")
    upgraded = main_database(database_path)
    upgraded.initialize()
    return upgraded


def _old_feed_indexes(connection: sqlite3.Connection) -> None:
    connection.execute("DROP INDEX index_session_entries_order")
    connection.execute("DROP INDEX index_session_entries_extension_owner")
    connection.execute(_OLD_ORDER_INDEX_SQL)


def _two_generations(connection: sqlite3.Connection) -> None:
    for generation, state in (("failed-one", "failed"), ("retired-one", "retired")):
        connection.execute(_GENERATION_SQL, (generation, state))
        connection.execute(_CURSOR_SQL, (generation,))
