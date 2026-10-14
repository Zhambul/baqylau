# Copyright (c) 2026 Zhambyl Yermagambet
"""Read one session's original input and facts across all its actor scopes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import interpretation_codec, observation_codec

if TYPE_CHECKING:
    from domain.ids import SessionId
    from extensions.models.interpretations import StoredCanonicalFact
    from extensions.models.observations import StoredObservation
    from repository.impl.sqlite import connection


def session_rows_sql(table: str, key: str) -> str:
    """Return a subquery that selects the keys of one session's rows in a table.

    A row names its session in `session_id`. An extension row without a
    `session_id` names it in its scope. One OR of the two conditions makes
    SQLite read the full table, which takes minutes in a large database. So
    each condition is a separate part that uses the session index. The
    subquery takes the session id two times.

    Returns:
        The subquery text.

    """
    return (
        f"SELECT {key} FROM {table} WHERE session_id=? "  # noqa: S608 -- Fixed table and column names.
        f"UNION ALL SELECT {key} FROM {table} WHERE session_id IS NULL AND json_extract(scope, '$.session_id')=?"
    )


_SESSION_RAW_SQL = (
    f"SELECT * FROM raw_events WHERE id IN ({session_rows_sql('raw_events', 'id')}) "  # noqa: S608 -- Fixed SQL.
    "AND id>? ORDER BY id LIMIT ?"
)
_SESSION_FACTS_SQL = (
    "SELECT * FROM canonical_events WHERE history_revision=? "  # noqa: S608 -- Fixed SQL.
    f"AND cursor IN ({session_rows_sql('canonical_events', 'cursor')}) ORDER BY cursor"
)


class SqliteSessionHistoryReader:
    """Read a session's input in arrival order and its facts of one history."""

    def __init__(self, database: connection.SqliteDatabase) -> None:
        """Store the database handle."""
        self.database = database

    def session_observations(
        self, session_id: SessionId, after_cursor: int, limit: int,
    ) -> tuple[StoredObservation, ...]:
        """Read every original input of one session, of all its actors, in arrival order.

        Returns:
            At most the limit, after the arrival cursor.

        """
        with self.database.read() as connection_handle:
            rows = connection_handle.execute(_SESSION_RAW_SQL, (session_id, session_id, after_cursor, limit)).fetchall()
        return tuple(observation_codec.stored_observation(row) for row in rows)

    def session_facts(self, session_id: SessionId, history_revision: str) -> tuple[StoredCanonicalFact, ...]:
        """Read every fact of one session in one history, in cursor order.

        Returns:
            The session's facts of both branches.

        """
        with self.database.read() as connection_handle:
            rows = connection_handle.execute(_SESSION_FACTS_SQL, (history_revision, session_id, session_id)).fetchall()
        return interpretation_codec.visible_facts(rows)
