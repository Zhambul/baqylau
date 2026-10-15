# Copyright (c) 2026 Zhambyl Yermagambet
"""Build a core store with hand-built journals of known ages and one shared body."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import databases, raw_events
from repository.impl.sqlite.journal_retention import SqliteJournalRetention
from tests import sqlite_test_fixtures as events

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Sequence
    from pathlib import Path

    from harness.models.raw_events import RawEvent
    from repository.impl.sqlite.connection import SqliteDatabase

OLD_TIME = 1_000.0
YOUNG_TIME = 2_000.0
CUTOFF = 1_500.0
STEP_GROUP = 100
SHARED_BODY = '{"shared": true}'
SHARED_DIGEST = "shared"
SHARED = (SHARED_DIGEST, SHARED_BODY)
RAW_EVENT_ID = "raw-{0}"
JOURNAL_TABLES = (
    "interpretation_journals", "interpretation_journal_steps", "interpretation_journal_bodies", "interpretation_bodies",
)
EVIDENCE_TABLES = ("raw_events", "interpretations", "interpretation_events", "canonical_events")
KEPT_JOURNALS_SQL = "SELECT raw_event_id FROM interpretation_journals ORDER BY rowid"
STORED_DIGESTS_SQL = "SELECT digest FROM interpretation_bodies ORDER BY digest"
_VERDICT_SQL = (
    "INSERT INTO interpretations(raw_event_id, translator_version, decision, completed_at) "
    "VALUES(?, '1', 'ignored_nonsemantic', ?)"
)
_JOURNAL_SQL = (
    "INSERT INTO interpretation_journals(history_revision, raw_event_id, proposal, codec_version) "
    "VALUES('default', ?, '{\"format_version\": 2}', 2)"
)
_STEP_SQL = (
    "INSERT INTO interpretation_journal_steps(history_revision, raw_event_id, step_index, stage, step) "
    "VALUES('default', ?, 0, 'core_activity', '{}')"
)
_BODY_SQL = (
    "INSERT OR IGNORE INTO interpretation_bodies(digest, kind, byte_length, body, created_at) "
    "VALUES(?, 'raw_input', ?, ?, ?)"
)
_LINK_SQL = "INSERT INTO interpretation_journal_bodies(history_revision, raw_event_id, digest) VALUES('default', ?, ?)"


class StepCount:
    """Count the SQLite steps of one connection, in groups of `STEP_GROUP`."""

    def __init__(self) -> None:
        """Start at zero."""
        self.steps = 0

    def __call__(self) -> int:
        """Count one group of steps and let the statement go on.

        Returns:
            Zero, so SQLite does not stop the statement.

        """
        self.steps += 1
        return 0


def journal_store(path: Path, old_count: int, young_count: int) -> SqliteDatabase:
    """Store a raw event, a verdict, and a journal for each old and then each young interpretation.

    Each journal has one step, one body of its own, and a link to one body
    that all journals share.

    Returns:
        The store.

    """
    ages = (OLD_TIME,) * old_count + (YOUNG_TIME,) * young_count
    database = databases.main_database(str(path))
    raw_events.SqliteRawEventRepository(database).record(_observations(len(ages)))
    with database.write() as connection:
        for index, completed_at in enumerate(ages):
            _write_journal(connection, RAW_EVENT_ID.format(index), completed_at)
    return database


def removal_steps(database: SqliteDatabase, completed_before: float, limit: int) -> int:
    """Count the SQLite steps of one retention batch.

    The store keeps one connection for each thread, so a step counter on
    that connection also counts the steps of the batch.

    Returns:
        The steps, in groups of `STEP_GROUP`, and at least 1.

    """
    count = StepCount()
    with database.read() as connection:
        connection.set_progress_handler(count, STEP_GROUP)
    SqliteJournalRetention(database).remove_journals(completed_before, limit)
    with database.read() as connection:
        connection.set_progress_handler(None, STEP_GROUP)
    return max(count.steps, 1)


def counts(database: SqliteDatabase, tables: Sequence[str]) -> dict[str, int]:
    """Count the rows of each table.

    Returns:
        The row count of each table.

    """
    with database.read() as connection:
        return {
            table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608 -- Test tables.
            for table in tables
        }


def column(database: SqliteDatabase, query: str) -> tuple[str, ...]:
    """Read the first column of one query.

    Returns:
        The values in query order.

    """
    with database.read() as connection:
        rows = connection.execute(query).fetchall()
    return tuple(str(row[0]) for row in rows)


def _observations(count: int) -> tuple[RawEvent, ...]:
    identities = [RAW_EVENT_ID.format(index) for index in range(count)]
    return tuple(events.a_raw_event(identity, identity) for identity in identities)


def _write_journal(connection: sqlite3.Connection, identity: str, completed_at: float) -> None:
    own = (f"own:{identity}", f'{{"raw_event_id": "{identity}"}}')
    connection.execute(_VERDICT_SQL, (identity, completed_at))
    connection.execute(_JOURNAL_SQL, (identity,))
    connection.execute(_STEP_SQL, (identity,))
    for digest, body in (own, SHARED):
        connection.execute(_BODY_SQL, (digest, len(body), body, completed_at))
        connection.execute(_LINK_SQL, (identity, digest))
