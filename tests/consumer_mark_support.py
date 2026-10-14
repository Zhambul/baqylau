# Copyright (c) 2026 Zhambyl Yermagambet
"""Build scope heads and observer cursors, and read the pending scopes of one test observer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models.scopes import ExtensionScope, SessionScope

from repository.contract.extension_observers import ObserverCursor
from repository.contract.pending_scope_query import PendingScopeQuery
from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.extension_observers import SqliteExtensionObserverRepository

if TYPE_CHECKING:
    from repository.impl.sqlite.connection import SqliteDatabase

OWNER = "test.observer"
DEFAULT = "default"
SESSION_KINDS = frozenset(("session",))
SCOPE_LIMIT = 10
_HEAD_SQL = "INSERT INTO canonical_scope_heads(history_revision, scope, head_cursor) VALUES('default', ?, ?)"
_CURSOR_SQL = (
    "INSERT INTO extension_observer_cursors(owner, scope, history_revision, generation, commit_cursor, updated_at) "
    "VALUES(?, ?, 'default', 'default', ?, 0)"
)


def settled_store(path: str, scope_count: int) -> SqliteDatabase:
    """Store scopes that the consumer read up to their heads, then settle its mark.

    Returns:
        The store.

    """
    database = main_database(path)
    with database.write() as connection:
        for index in range(scope_count):
            scope = session(index).model_dump_json()
            connection.execute(_HEAD_SQL, (scope, index + 1))
            connection.execute(_CURSOR_SQL, (OWNER, scope, index + 1))
    assert pending(database) == ()
    return database


def pending(
    database: SqliteDatabase, kinds: frozenset[str] = SESSION_KINDS, limit: int = SCOPE_LIMIT,
) -> tuple[ExtensionScope, ...]:
    """Read the pending default-history scopes of the test observer.

    Returns:
        The pending scopes.

    """
    return SqliteExtensionObserverRepository(database).pending_scopes(PendingScopeQuery(
        owner=OWNER, scope_kinds=kinds, history_revision=DEFAULT, generation=DEFAULT, limit=limit,
    ))


def advance(database: SqliteDatabase, scope: ExtensionScope, commit_cursor: int) -> None:
    """Move the test observer's cursor for one scope."""
    SqliteExtensionObserverRepository(database).advance(ObserverCursor(
        owner=OWNER, scope=scope, history_revision=DEFAULT, generation=DEFAULT, commit_cursor=commit_cursor,
    ))


def add_head(database: SqliteDatabase, scope: ExtensionScope, head_cursor: int) -> None:
    """Move one scope head as a new fact does."""
    with database.write() as connection:
        connection.execute(
            f"{_HEAD_SQL} ON CONFLICT(history_revision, scope) DO UPDATE SET head_cursor=excluded.head_cursor",
            (scope.model_dump_json(), head_cursor),
        )


def session(index: int) -> SessionScope:
    """Name one session scope of the test store.

    Returns:
        The scope.

    """
    return SessionScope(session_id=f"session-{index}", actor_id="lead", harness="codex")
