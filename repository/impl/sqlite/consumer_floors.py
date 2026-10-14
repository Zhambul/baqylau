# Copyright (c) 2026 Zhambyl Yermagambet
"""Start each live fact consumer at the canonical head of its first pass.

The floor is the cursor of a consumer in each scope that it has not read yet.
So a consumer that is enabled later does not read the facts from before.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

    from repository.impl.sqlite.connection import SqliteDatabase
    from repository.impl.sqlite.scope_heads import ConsumerCursorTable


def ensure_live_floor(
    sqlite_database: SqliteDatabase, consumer_cursor_table: ConsumerCursorTable, floor_key: tuple[str, ...],
) -> None:
    """Start one live consumer at the canonical head on its first pass; a later pass only reads.

    Each engine pass asks for the floor of each package. Only the first pass
    writes it, so the other passes take no write lock.
    """
    with sqlite_database.read() as connection_handle:
        if floor_cursor(connection_handle, consumer_cursor_table, floor_key) is not None:
            return
    with sqlite_database.write(notify_readers=False) as connection_handle:
        ensure_floor(connection_handle, consumer_cursor_table, floor_key)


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


def floor_cursor(
    connection_handle: sqlite3.Connection, consumer_cursor_table: ConsumerCursorTable, floor_key: tuple[str, ...],
) -> int | None:
    """Read the floor of one consumer.

    The key is owner, history revision, and generation.

    Returns:
        The floor cursor, or None before the first live pass.

    """
    floor = connection_handle.execute(
        "SELECT floor_cursor FROM extension_consumer_floors "
        "WHERE consumer=? AND owner=? AND history_revision=? AND generation=?",
        (consumer_cursor_table.consumer, *floor_key),
    ).fetchone()
    return None if floor is None else int(floor["floor_cursor"])
