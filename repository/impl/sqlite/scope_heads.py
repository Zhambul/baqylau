# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the scopes whose canonical head is after one consumer's own cursor."""

from __future__ import annotations

import time
from enum import StrEnum
from typing import TYPE_CHECKING

from baqylau_extension_api.models.scopes import ExtensionScope
from pydantic import TypeAdapter

from repository.impl.sqlite import consumer_marks

if TYPE_CHECKING:
    import sqlite3

    from repository.contract.pending_scope_query import PendingScopeQuery
    from repository.impl.sqlite.connection import SqliteDatabase


class ConsumerCursorTable(StrEnum):
    """Name the fixed cursor table of each fact consumer."""

    PROJECTION = "extension_projection_cursors"
    OBSERVER = "extension_observer_cursors"

    @property
    def consumer(self) -> str:
        """The consumer name that its floor rows use."""
        return "projection" if self is ConsumerCursorTable.PROJECTION else "observer"


_SCOPE_ADAPTER: TypeAdapter[ExtensionScope] = TypeAdapter(ExtensionScope)
_PENDING_SQL = (
    "SELECT heads.scope, heads.head_cursor FROM canonical_scope_heads AS heads "
    "LEFT JOIN {table} AS cursors ON cursors.owner=? AND cursors.scope=heads.scope "
    "AND cursors.history_revision=heads.history_revision AND cursors.generation=? "
    "LEFT JOIN extension_consumer_floors AS floors ON floors.consumer=? AND floors.owner=? "
    "AND floors.history_revision=heads.history_revision AND floors.generation=? "
    "WHERE heads.history_revision=? AND heads.head_cursor > ? "
    "AND heads.scope_kind IN (SELECT value FROM json_each(?)) "
    "AND heads.head_cursor > COALESCE(cursors.commit_cursor, floors.floor_cursor, 0) "
    "ORDER BY heads.head_cursor, heads.scope LIMIT ?"
)


def read_pending(
    sqlite_database: SqliteDatabase, consumer_cursor_table: ConsumerCursorTable, pending_scope_query: PendingScopeQuery,
) -> tuple[ExtensionScope, ...]:
    """Read the pending scopes; read only the mark and the newest head when no head is after the mark.

    A read that must move the mark repeats in one write transaction, so a
    change that deletes the marks cannot come between the read and the move.
    A scope that stays pending keeps the mark below its head, and its passes
    stay reads.

    Returns:
        At most the requested number of scopes, oldest head first.

    """
    if not pending_scope_query.scope_kinds:
        return ()
    consumer = consumer_cursor_table.consumer
    with sqlite_database.read() as connection_handle:
        mark = consumer_marks.read_mark(connection_handle, consumer, pending_scope_query)
        if consumer_marks.newest_head(connection_handle, pending_scope_query.history_revision) <= mark:
            return ()
        rows = _rows_after(connection_handle, consumer_cursor_table, pending_scope_query, mark)
        if consumer_marks.settled(connection_handle, pending_scope_query.history_revision, _oldest_head(rows)) <= mark:
            return tuple(_SCOPE_ADAPTER.validate_json(row["scope"]) for row in rows)
    with sqlite_database.write(notify_readers=False) as connection_handle:
        mark = consumer_marks.read_mark(connection_handle, consumer, pending_scope_query)
        rows = _rows_after(connection_handle, consumer_cursor_table, pending_scope_query, mark)
        settled = consumer_marks.settled(connection_handle, pending_scope_query.history_revision, _oldest_head(rows))
        if settled > mark:
            consumer_marks.write_mark(connection_handle, consumer, pending_scope_query, settled)
        return tuple(_SCOPE_ADAPTER.validate_json(row["scope"]) for row in rows)


def _rows_after(
    connection_handle: sqlite3.Connection,
    consumer_cursor_table: ConsumerCursorTable,
    pending_scope_query: PendingScopeQuery,
    mark: int,
) -> list[sqlite3.Row]:
    return connection_handle.execute(_PENDING_SQL.format(table=consumer_cursor_table), (
        pending_scope_query.owner,
        pending_scope_query.generation,
        consumer_cursor_table.consumer,
        pending_scope_query.owner,
        pending_scope_query.generation,
        pending_scope_query.history_revision,
        mark,
        consumer_marks.scope_kinds(pending_scope_query),
        pending_scope_query.limit,
    )).fetchall()


def _oldest_head(rows: list[sqlite3.Row]) -> int | None:
    return int(rows[0]["head_cursor"]) if rows else None


def consumer_cursor(
    connection_handle: sqlite3.Connection, consumer_cursor_table: ConsumerCursorTable, cursor_key: tuple[str, ...],
) -> int:
    """Read one consumer's cursor for one scope, or its floor, or zero.

    The key is owner, scope, history revision, and generation.

    Returns:
        The stored cursor, the owner's floor before its first cursor, or zero.

    """
    row = connection_handle.execute(
        f"SELECT commit_cursor FROM {consumer_cursor_table} "  # noqa: S608 -- Fixed consumer table.
        "WHERE owner=? AND scope=? AND history_revision=? AND generation=?",
        cursor_key,
    ).fetchone()
    if row is not None:
        return int(row["commit_cursor"])
    owner, _scope, history_revision, generation = cursor_key
    return _floor(connection_handle, consumer_cursor_table, (owner, history_revision, generation))


def ensure_floor(
    connection_handle: sqlite3.Connection, consumer_cursor_table: ConsumerCursorTable, floor_key: tuple[str, ...],
) -> None:
    """Start one live consumer at the canonical head on its first pass; keep an existing floor.

    The key is owner, history revision, and generation.
    """
    owner, history_revision, generation = floor_key
    connection_handle.execute(
        "INSERT OR IGNORE INTO extension_consumer_floors(consumer, owner, history_revision, generation, "
        "floor_cursor, created_at) SELECT ?, ?, ?, ?, COALESCE(MAX(cursor), 0), ? FROM canonical_events "
        "WHERE history_revision=?",
        (consumer_cursor_table.consumer, owner, history_revision, generation, time.time(), history_revision),
    )


def _floor(
    connection_handle: sqlite3.Connection, consumer_cursor_table: ConsumerCursorTable, floor_key: tuple[str, ...],
) -> int:
    floor = connection_handle.execute(
        "SELECT floor_cursor FROM extension_consumer_floors "
        "WHERE consumer=? AND owner=? AND history_revision=? AND generation=?",
        (consumer_cursor_table.consumer, *floor_key),
    ).fetchone()
    return 0 if floor is None else int(floor["floor_cursor"])
