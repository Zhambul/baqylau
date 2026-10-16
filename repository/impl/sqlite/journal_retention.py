# Copyright (c) 2026 Zhambyl Yermagambet
"""Remove the journals of old interpretations in small batches.

A journal is debug data. An exact commit retry reads it again within
seconds, and the audit command reads its steps. No reprocess, rebuild, or
read model reads it. The verdict, the source links, the facts, and the raw
input stay, so an old interpretation looks the same as one from before the
journals. Other journals can share a body, so a body goes with its last link.

Deleted rows leave free pages in the file. New rows use them again, so a
batch gives back to the file system only the free pages above a reserve,
and a bounded number in each batch (`incremental_vacuum`). This works only
in a file with `auto_vacuum=INCREMENTAL`; in an older file it does nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import starmap
from typing import TYPE_CHECKING, NamedTuple

from repository.contract.interpretations import JournalRetention
from repository.impl.sqlite.connection import SqliteDatabase

if TYPE_CHECKING:
    import sqlite3

    from domain.ids import RawEventId


# New rows use about this many free pages again before the next batch, so
# these stay in the file (32 MB). To move a page to the end costs about two
# page writes, so a page that is used again soon is cheaper to keep.
KEPT_FREE_PAGES = 8_192
# At most this many free pages go back in one batch (16 MB). On a 7 GB store
# this holds the write lock for about 0.13 s more and writes about 32 MB.
VACUUM_PAGES = 4_096


class JournalKey(NamedTuple):
    """Name one journal by its history and its raw event."""

    history_revision: str
    raw_event_id: RawEventId


# Journals are in insert order. A batch reads only the oldest `limit` rows, so
# it never reads the young journals that it must keep.
_OLD_JOURNALS_SQL = (
    "SELECT journal.history_revision, journal.raw_event_id FROM ("
    "SELECT history_revision, raw_event_id FROM interpretation_journals ORDER BY rowid LIMIT ?"
    ") AS journal JOIN interpretations AS interpretation USING(history_revision, raw_event_id) "
    "WHERE interpretation.completed_at < ?"
)
_LINKED_DIGESTS_SQL = "SELECT digest FROM interpretation_journal_bodies WHERE history_revision=? AND raw_event_id=?"
_DELETE_JOURNAL_SQL = tuple(
    f"DELETE FROM {table} WHERE history_revision=? AND raw_event_id=?"  # noqa: S608 -- Fixed table names.
    for table in ("interpretation_journal_steps", "interpretation_journal_bodies", "interpretation_journals")
)
_DELETE_UNLINKED_BODY_SQL = (
    "DELETE FROM interpretation_bodies WHERE digest=? AND NOT EXISTS("
    "SELECT 1 FROM interpretation_journal_bodies AS link WHERE link.digest=interpretation_bodies.digest)"
)


@dataclass(frozen=True)
class SqliteJournalRetention(JournalRetention):
    """Delete old journal headers, steps, body links, and unlinked bodies."""

    database: SqliteDatabase

    def remove_journals(self, completed_before: float, limit: int) -> int:
        """Remove one batch of old journals in one transaction.

        Returns:
            The number of removed journals. Less than `limit` means that the batch reached the young journals.

        """
        with self.database.write(notify_readers=False) as connection:
            keys = _old_journals(connection, completed_before, limit)
            _remove(connection, keys)
            _give_back_free_pages(connection)
        return len(keys)


def _old_journals(connection: sqlite3.Connection, completed_before: float, limit: int) -> list[JournalKey]:
    rows = connection.execute(_OLD_JOURNALS_SQL, (limit, completed_before)).fetchall()
    return list(starmap(JournalKey, rows))


def _linked_digests(connection: sqlite3.Connection, journal_key: JournalKey) -> list[str]:
    rows = connection.execute(_LINKED_DIGESTS_SQL, journal_key).fetchall()
    return [row[0] for row in rows]


def _remove(connection: sqlite3.Connection, keys: list[JournalKey]) -> None:
    digests = sorted({digest for journal_key in keys for digest in _linked_digests(connection, journal_key)})
    for statement in _DELETE_JOURNAL_SQL:
        connection.executemany(statement, keys)
    connection.executemany(_DELETE_UNLINKED_BODY_SQL, ((digest,) for digest in digests))


def _give_back_free_pages(connection: sqlite3.Connection) -> None:
    free_pages = int(connection.execute("PRAGMA freelist_count").fetchone()[0])
    pages = min(free_pages - KEPT_FREE_PAGES, VACUUM_PAGES)
    if pages > 0:
        # The pragma moves one page for each result row, so all rows must be read.
        connection.execute(f"PRAGMA incremental_vacuum({pages})").fetchall()
