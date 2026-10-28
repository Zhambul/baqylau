# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the rows that an open page or view reads after each store change by a narrow index.

After each store change, an open session page reads the open questions of its
session, and an open extension view reads its next record change. Before, the
first read went through all feed rows of the session (a long session has more
than 100,000), and the second through all records of the extension owner.
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from domain import entry_attention
from domain.ids import AttentionId, CanonicalEventId
from tests import (
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
    sqlite_test_migrations,
)
from tests.test_sqlite_extension_record_changes import DEFAULT_GENERATION, FIRST_CURSOR, OWNER, SCOPE, put_one

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable

    from domain.entries import SessionEntry
    from domain.entry_base import EntryBody

QUESTION = AttentionId("question-one")
SESSION = sqlite_test_migrations.SESSION
TYPE_INDEX = "index_session_entries_type"
CHANGE_INDEX = "index_extension_records_changes"


def test_open_questions_use_the_type_index(main: repository_dependencies.SqliteDatabase) -> None:
    """The open questions come from the type index, not from all feed rows of the session."""
    store = test_dependencies.SqliteSessionDataRepository(main)

    plans = _plans(main, "entry_type IN", partial(store.pending_attention, SESSION))

    assert len(plans) == 1
    assert TYPE_INDEX in plans[0]


def test_open_questions_keep_the_feed_order(main: repository_dependencies.SqliteDatabase) -> None:
    """An answer closes its earlier question, also when the type index gives the answer first."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    _write(store, _entry("question", entry_attention.QuestionAskedBody(QUESTION, ())), 2)
    _write(store, _entry("answer", entry_attention.QuestionAnsweredBody(QUESTION)), 3)

    assert store.pending_attention(SESSION) == ()


def test_record_changes_use_the_change_index(main: repository_dependencies.SqliteDatabase) -> None:
    """The next change boundary and its rows come from the change index, not from all owner records."""
    put_one(test_dependencies.SqliteSessionDataRepository(main), 0, FIRST_CURSOR)
    reader = repository_dependencies.SqliteExtensionRecordRepository(main)

    plans = _plans(main, "FROM extension_records", partial(reader.record_changes, OWNER, SCOPE, DEFAULT_GENERATION, 0))

    assert len(plans) == len(("boundary", "rows"))
    assert all(CHANGE_INDEX in plan for plan in plans)


def _entry(entry_id: str, body: EntryBody) -> SessionEntry:
    return replace(sqlite_test_migrations.an_entry(entry_id), entry_id=CanonicalEventId(entry_id), body=body)


def _write(store: test_dependencies.SqliteSessionDataRepository, entry: SessionEntry, cursor: int) -> None:
    store.apply(SESSION, repository_dependencies.SessionDataChanges(entries=(entry,)), cursor)


def _plans(main: repository_dependencies.SqliteDatabase, marker: str, run: Callable[[], object]) -> list[str]:
    statements: list[str] = []
    with main.read() as connection:
        connection.set_trace_callback(statements.append)
    run()
    with main.read() as connection:
        connection.set_trace_callback(None)
        return [_plan(connection, statement) for statement in statements if marker in statement]


def _plan(connection: sqlite3.Connection, statement: str) -> str:
    rows = connection.execute(f"EXPLAIN QUERY PLAN {statement}").fetchall()
    return " | ".join(str(row["detail"]) for row in rows)
