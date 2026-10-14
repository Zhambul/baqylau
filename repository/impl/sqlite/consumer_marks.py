# Copyright (c) 2026 Zhambyl Yermagambet
"""Read and move the mark of one fact consumer: no scope with its head at or below the mark is pending.

A mark is valid only for the scope kinds that it was written for. A change
that makes an older scope pending again deletes the marks in its own
transaction: a history switch and a projection generation change do this.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

if TYPE_CHECKING:
    import sqlite3

    from repository.contract.pending_scope_query import PendingScopeQuery

_KINDS_ADAPTER: TypeAdapter[list[str]] = TypeAdapter(list[str])
_NEWEST_HEAD_SQL = "SELECT MAX(head_cursor) AS head FROM canonical_scope_heads WHERE history_revision=?"
_MARK_SQL = (
    "SELECT mark_cursor FROM extension_consumer_marks "
    "WHERE consumer=? AND owner=? AND history_revision=? AND generation=? AND scope_kinds=?"
)
_MARK_WRITE_SQL = (
    "INSERT INTO extension_consumer_marks(consumer, owner, history_revision, generation, scope_kinds, mark_cursor, "
    "updated_at) VALUES(?, ?, ?, ?, ?, ?, ?) ON CONFLICT(consumer, owner, history_revision, generation) "
    "DO UPDATE SET scope_kinds=excluded.scope_kinds, mark_cursor=excluded.mark_cursor, updated_at=excluded.updated_at"
)


def read_mark(connection_handle: sqlite3.Connection, consumer: str, pending_scope_query: PendingScopeQuery) -> int:
    """Read the consumer's mark for the same scope kinds.

    Returns:
        The mark, or zero when the consumer has no mark for these kinds.

    """
    row = connection_handle.execute(_MARK_SQL, _key(consumer, pending_scope_query)).fetchone()
    return 0 if row is None else int(row["mark_cursor"])


def write_mark(
    connection_handle: sqlite3.Connection, consumer: str, pending_scope_query: PendingScopeQuery, mark_cursor: int,
) -> None:
    """Replace the consumer's mark."""
    mark_values = (*_key(consumer, pending_scope_query), mark_cursor, time.time())
    connection_handle.execute(_MARK_WRITE_SQL, mark_values)


def newest_head(connection_handle: sqlite3.Connection, history_revision: str) -> int:
    """Read the newest scope head of one history. A new fact always gets a cursor after it.

    Returns:
        The newest head, or zero when the history has no fact.

    """
    row = connection_handle.execute(_NEWEST_HEAD_SQL, (history_revision,)).fetchone()
    return int(row["head"] or 0)


def settled(connection_handle: sqlite3.Connection, history_revision: str, oldest_pending_head: int | None) -> int:
    """Find the highest mark that keeps the rule: no scope below the oldest pending head is pending.

    Returns:
        The head before the oldest pending head, or the newest head when no
        scope is pending.

    """
    if oldest_pending_head is not None:
        return oldest_pending_head - 1
    return newest_head(connection_handle, history_revision)


def scope_kinds(pending_scope_query: PendingScopeQuery) -> str:
    """Write the declared scope kinds in one fixed order.

    Returns:
        The kinds as a JSON list.

    """
    return _KINDS_ADAPTER.dump_json(sorted(pending_scope_query.scope_kinds)).decode()


def _key(consumer: str, pending_scope_query: PendingScopeQuery) -> tuple[str, str, str, str, str]:
    return (
        consumer,
        pending_scope_query.owner,
        pending_scope_query.history_revision,
        pending_scope_query.generation,
        scope_kinds(pending_scope_query),
    )
