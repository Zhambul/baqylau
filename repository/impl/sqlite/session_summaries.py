# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the session lists for the resume picker and the insights page."""

from __future__ import annotations

from itertools import groupby
from operator import itemgetter
from typing import TYPE_CHECKING

from domain.references import ModelReference
from repository.contract import session_summaries as summaries
from repository.impl.sqlite import legacy_usage, session_data_aggregate
from repository.mapper import documents

if TYPE_CHECKING:
    import sqlite3

    from domain.ids import HarnessName
    from repository.impl.sqlite.connection import SqliteDatabase

_VISIBLE = "WHERE json_extract(session.payload, '$.harness') NOT IN (SELECT value FROM json_each(?))"


def resume_candidates(
    sqlite_database: SqliteDatabase, hidden: tuple[HarnessName, ...],
) -> tuple[summaries.ResumeCandidate, ...]:
    """Read the lead settings and the most recent activity of each visible session.

    Returns:
        The sessions, including sessions that have no lead actor yet.

    """
    with sqlite_database.read() as connection:
        found = connection.execute(
            "SELECT session.*, json_extract(actor.payload, '$.model') AS model, "  # noqa: S608 -- Fixed SQL.
            "json_extract(actor.payload, '$.effort') AS effort, "
            "(SELECT MAX(occurred_at) FROM session_entries AS entry "
            "WHERE entry.session_id = session.session_id) AS occurred_at "
            "FROM session_data AS session LEFT JOIN session_data_actors AS actor "
            "ON actor.session_id = session.session_id "
            "AND actor.actor_id = json_extract(session.payload, '$.lead_actor_id') " + _VISIBLE,
            (documents.encode_document(hidden).decode(),),
        ).fetchall()
    return tuple(_candidate(row) for row in found)


def _candidate(row: sqlite3.Row) -> summaries.ResumeCandidate:
    model = row["model"]
    return summaries.ResumeCandidate(
        session=session_data_aggregate.session_facts(row),
        last_activity_at=row["occurred_at"],
        model=None if model is None else documents.decode_document(ModelReference, model),
        effort=row["effort"],
    )


def session_usage(
    sqlite_database: SqliteDatabase, hidden: tuple[HarnessName, ...],
) -> tuple[summaries.SessionUsage, ...]:
    """Read usage for each actor without reading the session feed.

    Returns:
        Sessions in store order with usage in actor order.

    """
    with sqlite_database.read() as connection:
        found = connection.execute(
            "SELECT session.*, actor.actor_id, actor.revision AS actor_revision, "
            "json_extract(actor.payload, '$.usage') AS usage, "
            "json_extract(actor.payload, '$.model.name') AS model_name "
            "FROM session_data AS session LEFT JOIN session_data_actors AS actor "
            "ON actor.session_id = session.session_id " + _VISIBLE + " ORDER BY session.rowid, actor.actor_id",
            (documents.encode_document(hidden).decode(),),
        ).fetchall()
        groups = groupby(found, key=itemgetter("session_id"))
        return tuple(_usage(connection, tuple(group)) for _, group in groups)


def _usage(connection: sqlite3.Connection, group: tuple[sqlite3.Row, ...]) -> summaries.SessionUsage:
    session = session_data_aggregate.session_facts(group[0])
    return summaries.SessionUsage(
        session=session,
        actors=tuple(
            summaries.ActorUsageSummary(row["model_name"], legacy_usage.actor_usage(connection, session.harness, row))
            for row in group if row["usage"] is not None
        ),
    )
