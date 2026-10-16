# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the write policy of the main store: its pragmas, its indexes, and its free pages."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import journal_retention
from repository.impl.sqlite.connection import SqliteDatabase, SqlitePragmas
from repository.impl.sqlite.databases import audit_database, main_database
from repository.impl.sqlite.schema import MAIN_MIGRATIONS, MAIN_SCHEMA, MAIN_SCHEMA_VERSION
from tests.extension_host import journal_retention_fixture as journals

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

INCREMENTAL = 2
NORMAL = 1
SQLITE_DEFAULT_CHECKPOINT = 1_000
MAIN_NAME = "main.db"
LARGE_BODY_BYTES = 400_000
KEPT_IN_TEST = 10
STEP_IN_TEST = 20
PAGE_COUNT = "page_count"
FREE_PAGES = "freelist_count"
POLICY_PRAGMAS = ("synchronous", "wal_autocheckpoint", "auto_vacuum")
INDEX_NAMES_SQL = "SELECT name FROM sqlite_master WHERE type='index'"
REMOVED_INDEXES = ("index_raw_by_scope", "index_raw_owner_source", "index_journal_raw_history")
_OLD_INDEXES = (
    "CREATE INDEX index_raw_by_scope ON raw_events(scope, id)",
    "CREATE INDEX index_raw_owner_source ON raw_events(source_owner, scope, source_identity, id)",
    "CREATE INDEX index_journal_raw_history ON interpretation_journals(raw_event_id, history_revision)",
    "UPDATE schema_version SET version=46 WHERE id=1",
)
_LARGE_BODY_SQL = (
    "INSERT INTO interpretation_bodies(digest, kind, byte_length, body, created_at) "
    "VALUES('large', 'raw_input', ?, ?, 0)"
)
_LARGE_LINK_SQL = (
    "INSERT INTO interpretation_journal_bodies(history_revision, raw_event_id, digest) VALUES('default', ?, 'large')"
)


def test_write_connections_use_the_store_policy(tmp_path: Path) -> None:
    """The main store syncs at checkpoints only and keeps a long WAL; the audit keeps the SQLite default.

    A store made before incremental vacuum keeps its mode until a VACUUM changes it.
    """
    old_path = str(tmp_path / "old.db")
    old = SqliteDatabase(old_path, MAIN_SCHEMA, MAIN_SCHEMA_VERSION, SqlitePragmas(auto_vacuum=None), MAIN_MIGRATIONS)
    old.initialize()

    main = main_database(str(tmp_path / MAIN_NAME))
    audit = audit_database(str(tmp_path / "audit.db"))

    assert _policy(main) == (NORMAL, 10_000, INCREMENTAL)
    assert _policy(audit) == (NORMAL, SQLITE_DEFAULT_CHECKPOINT, 0)
    assert _policy(main_database(old_path)) == (NORMAL, 10_000, 0)


def test_upgrade_removes_unused_indexes(tmp_path: Path) -> None:
    """Version 47 removes the three indexes that no query uses."""
    path = str(tmp_path / MAIN_NAME)
    with main_database(path).write() as connection:
        for statement in _OLD_INDEXES:
            connection.execute(statement)

    with main_database(path).read() as connection:
        names = {row[0] for row in connection.execute(INDEX_NAMES_SQL).fetchall()}
        version = connection.execute("SELECT version FROM schema_version WHERE id=1").fetchone()[0]

    assert (set(REMOVED_INDEXES) & names, version) == (set(), MAIN_SCHEMA_VERSION)


def test_retention_gives_back_free_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A batch gives the free pages above the reserve back to the file system."""
    database = _store_with_large_old_journal(tmp_path)
    monkeypatch.setattr(journal_retention, "KEPT_FREE_PAGES", KEPT_IN_TEST)
    pages_before = _count(database, PAGE_COUNT)

    journal_retention.SqliteJournalRetention(database).remove_journals(journals.CUTOFF, 10)

    assert _count(database, FREE_PAGES) == KEPT_IN_TEST
    assert _count(database, PAGE_COUNT) < pages_before


def test_retention_gives_back_a_bounded_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One batch moves at most its step of pages, so it holds the write lock for a short time."""
    database = _store_with_large_old_journal(tmp_path)
    monkeypatch.setattr(journal_retention, "KEPT_FREE_PAGES", 0)
    monkeypatch.setattr(journal_retention, "VACUUM_PAGES", STEP_IN_TEST)
    retention = journal_retention.SqliteJournalRetention(database)
    retention.remove_journals(0, 1)
    pages_before = _count(database, PAGE_COUNT)

    retention.remove_journals(journals.CUTOFF, 10)

    assert _count(database, PAGE_COUNT) == pages_before - STEP_IN_TEST
    assert _count(database, FREE_PAGES) > 0


def _store_with_large_old_journal(tmp_path: Path) -> SqliteDatabase:
    database = journals.journal_store(tmp_path / MAIN_NAME, old_count=1, young_count=1)
    body = "x" * LARGE_BODY_BYTES
    with database.write() as connection:
        connection.execute(_LARGE_BODY_SQL, (LARGE_BODY_BYTES, body))
        connection.execute(_LARGE_LINK_SQL, (journals.RAW_EVENT_ID.format(0),))
    return database


def _policy(database: SqliteDatabase) -> tuple[int, ...]:
    return tuple(_count(database, name) for name in POLICY_PRAGMAS)


def _count(database: SqliteDatabase, pragma: str) -> int:
    with database.read() as connection:
        return int(connection.execute(f"PRAGMA {pragma}").fetchone()[0])
