# Copyright (c) 2026 Zhambyl Yermagambet
"""The read model over SQLite: three tables, one cursor, one write method.

Every write goes through `apply_page`, which is one transaction over all three
tables plus the progress mark for a page of facts. That is the whole
concurrency design: one writer thread stamps rows with the event's monotonic
cursor, and every reader asks the same question — "what changed after C?" — of
an index.

The canonical event cursor stamps every row that event changes. It is already
global, monotonic, and durable, so a rebuild or a second process cannot make a
live stream move backwards.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from domain import entries
from domain.ids import ActorId, HarnessName, SessionId
from domain.lifecycle import LifecycleState
from repository.contract import session_data as contracts, session_data_page, session_summaries as summaries
from repository.impl.sqlite import (
    read_model_views,
    session_data_aggregate as aggregate_mapper,
    session_data_progress,
    session_data_write as write_mapper,
    session_entry_rows as entry_rows_read,
    session_summaries,
)

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Collection, Sequence

    from domain.session_state import SessionData
    from repository.impl.sqlite.connection import SqliteDatabase

SESSION_ID_COLUMN = "session_id"
REVISION_COLUMN = "revision"
# A list of session identifiers in one SQL parameter, for `json_each`.
_SESSION_IDS: TypeAdapter[list[SessionId]] = TypeAdapter(list[SessionId])


_ROW_KEY_SQL = "SELECT commit_cursor, cursor FROM session_entries WHERE cursor=?"


class _SqliteSessionDataState(contracts.SessionDataRepository):
    """Store the database for session-data operations."""

    def __init__(self, sqlite_database: SqliteDatabase) -> None:
        """Initialize the object."""
        self.sqlite_database = sqlite_database


class _SqliteSessionDataWrite(_SqliteSessionDataState):
    """Write session data and read write progress."""

    def apply(
        self,
        session_id: SessionId,
        session_data_changes: contracts.SessionDataChanges,
        canonical_cursor: int,
    ) -> int:
        # The canonical cursor is the stable identity of this change. Using a
        # process-local counter here made a daemon that started during a rebuild
        # keep handing out its stale, lower values after the rebuild finished.
        # Browsers had already passed those values and never received the rows.
        """Apply one fact as a page of one fact.

        Returns:
            The cursor of the fact.

        """
        fact_changes = session_data_page.FactChanges(session_id, canonical_cursor, session_data_changes)
        self.apply_page((fact_changes,), canonical_cursor)
        return canonical_cursor

    def apply_page(self, fact_changes: Sequence[session_data_page.FactChanges], canonical_cursor: int) -> None:
        """Write the changes of a page of facts and the progress mark in one transaction.

        A page with no change moves only the progress mark and wakes no reader.
        """
        changed = any(not fact.changes.empty for fact in fact_changes)
        with self.sqlite_database.write(notify_readers=changed) as connection:
            write_mapper.apply_page_changes(connection, fact_changes, canonical_cursor)

    def progress(self) -> int:
        """Return the progress.

        Returns:
            Progress.

        """
        with self.sqlite_database.read() as connection:
            return session_data_progress.read_progress(connection)

    def advance_past_extensions(self, canonical_cursor: int) -> None:
        """Advance only this core consumer, without a session or a display notice."""
        with self.sqlite_database.write(notify_readers=False) as connection:
            session_data_progress.advance_extensions(connection, canonical_cursor)

    def clear(self) -> None:
        """Clear clear."""
        with self.sqlite_database.write() as connection:
            write_mapper.clear_read_model(connection)

    def high_water_cursor(self) -> int:
        """Return the high water cursor.

        Returns:
            High water cursor.

        """
        with self.sqlite_database.read() as connection:
            found = connection.execute(
                "SELECT MAX(value) AS value FROM ("
                "SELECT MAX(commit_cursor) AS value FROM session_entries "
                "UNION ALL SELECT MAX(revision) FROM session_data "
                "UNION ALL SELECT MAX(revision) FROM session_data_actors)",
            ).fetchone()
        return int(found["value"] or 0)


class _SqliteSessionDataAggregateRead(_SqliteSessionDataState):
    """Read session aggregates."""

    def read(self, session_id: SessionId) -> SessionData | None:
        """Return read.

        Returns:
            Read.

        """
        session_id_text = str(session_id)
        with self.sqlite_database.read() as connection:
            session_row = connection.execute(
                f"SELECT session_data.*, {aggregate_mapper.NEWEST_ENTRY_COLUMNS} "  # noqa: S608 -- Fixed SQL.
                "FROM session_data WHERE session_id=?",
                (session_id_text,),
            ).fetchone()
            if session_row is None:
                return None
            actor_rows = connection.execute(
                "SELECT * FROM session_data_actors WHERE session_id=? ORDER BY actor_id",
                (session_id_text,),
            ).fetchall()
        return aggregate_mapper.aggregate(session_row, actor_rows, session_row["cursor"], session_row["occurred_at"])

    def visible(self) -> tuple[SessionData, ...]:
        """Return the visible.

        Returns:
            Visible.

        """
        with self.sqlite_database.read() as connection:
            session_rows = connection.execute(
                f"SELECT session_data.*, {aggregate_mapper.NEWEST_ENTRY_COLUMNS} FROM session_data",  # noqa: S608
            ).fetchall()
            actor_rows = connection.execute(
                "SELECT * FROM session_data_actors ORDER BY session_id, actor_id",
            ).fetchall()
        return aggregate_mapper.aggregates(session_rows, actor_rows)

    def running(self) -> tuple[SessionData, ...]:
        """Return the running.

        Returns:
            Running.

        """
        with self.sqlite_database.read() as connection:
            session_rows = connection.execute(
                f"SELECT session_data.*, {aggregate_mapper.NEWEST_ENTRY_COLUMNS} "  # noqa: S608 -- Fixed SQL.
                "FROM session_data WHERE json_extract(payload, '$.state') = ?",
                (LifecycleState.RUNNING.value,),
            ).fetchall()
            if not session_rows:
                return ()
            session_ids = tuple(str(row[SESSION_ID_COLUMN]) for row in session_rows)
            actor_rows = _actor_rows(connection, session_ids)
        return aggregate_mapper.aggregates(session_rows, actor_rows)

    def running_actors(self) -> tuple[contracts.RunningActor, ...]:
        """Return the running actors of the running sessions.

        This reads no feed rows and decodes no documents, so that the
        engine can read it on each pass.

        Returns:
            Running actors.

        """
        running = LifecycleState.RUNNING.value
        with self.sqlite_database.read() as connection:
            # CROSS JOIN reads the few running sessions first, and then only
            # their actors. The other order reads the document of each actor.
            found = connection.execute(
                "SELECT actor.session_id, actor.actor_id, json_extract(session.payload, '$.harness') AS harness "
                "FROM session_data AS session CROSS JOIN session_data_actors AS actor "
                "ON actor.session_id = session.session_id "
                "WHERE json_extract(session.payload, '$.state') = ? "
                "AND json_extract(actor.payload, '$.state') = ? "
                "ORDER BY actor.session_id, actor.actor_id",
                (running, running),
            ).fetchall()
        return tuple(
            contracts.RunningActor(
                session_id=SessionId(row[SESSION_ID_COLUMN]),
                actor_id=ActorId(row["actor_id"]),
                harness=HarnessName(row["harness"]),
            )
            for row in found
        )

    def working_directories(self) -> tuple[str, ...]:
        """Return the working directories.

        Returns:
            Working directories.

        """
        with self.sqlite_database.read() as connection:
            rows = connection.execute(
                "SELECT json_extract(payload, '$.working_directory') AS directory, "
                "MAX(COALESCE(json_extract(payload, '$.finished_at'), "
                "json_extract(payload, '$.started_at'), 0)) AS last_used_at "
                "FROM session_data "
                "WHERE json_extract(payload, '$.working_directory') != '' "
                "GROUP BY directory "
                "ORDER BY last_used_at DESC, directory",
            ).fetchall()
        return tuple(str(row["directory"]) for row in rows)

    def lead_sessions(self, session_ids: Collection[SessionId]) -> tuple[contracts.SessionLead, ...]:
        """Return the named sessions, each with its lead actor.

        Returns:
            Lead sessions, in the order of their identifiers.

        """
        names = _SESSION_IDS.dump_json(list(session_ids)).decode()
        with self.sqlite_database.read() as connection:
            session_rows = connection.execute(
                "SELECT * FROM session_data WHERE session_id IN (SELECT value FROM json_each(?)) ORDER BY session_id",
                (names,),
            ).fetchall()
            lead_rows = connection.execute(
                "SELECT actor.* FROM session_data_actors AS actor "
                "JOIN session_data AS session "
                "ON session.session_id = actor.session_id "
                "AND actor.actor_id = json_extract(session.payload, '$.lead_actor_id') "
                "WHERE session.session_id IN (SELECT value FROM json_each(?))",
                (names,),
            ).fetchall()
        leads = {row[SESSION_ID_COLUMN]: aggregate_mapper.actor_facts(row) for row in lead_rows}
        return tuple(
            contracts.SessionLead(
                session=aggregate_mapper.session_facts(session_row),
                lead=leads.get(session_row[SESSION_ID_COLUMN]),
            )
            for session_row in session_rows
        )


class _SqliteSessionDataEntryRead(_SqliteSessionDataState):
    """Read session entry feeds and deltas."""

    def entries_page(
        self,
        session_id: SessionId,
        *,
        at: int | None = None,
        before: int | None = None,
        limit: int = 200,
    ) -> contracts.EntryPage:
        """Return the entries page.

        Returns:
            Entries page.

        """
        found = self._entry_page_rows(session_id, at, before, limit)
        has_more = len(found) > limit
        page = list(reversed(found[:limit]))
        entries = tuple(aggregate_mapper.entry(row) for row in page)
        return contracts.EntryPage(
            entries=entries,
            oldest_cursor=entries[0].cursor if entries else 0,
            has_more=has_more,
        )

    def entries_of_types(
        self,
        session_id: SessionId,
        entry_types: Sequence[str],
    ) -> tuple[entries.SessionEntry, ...]:
        """Return the entries of types.

        Returns:
            Entries of types.

        """
        if not entry_types:
            return ()
        names = ",".join("?" for _name in entry_types)
        with self.sqlite_database.read() as connection:
            found = connection.execute(
                "SELECT * FROM session_entries "  # noqa: S608 -- Only ? placeholders vary; values are bound.
                f"WHERE session_id=? AND entry_type IN ({names})",
                (str(session_id), *entry_types),
            ).fetchall()
        # The rows are sorted here. With an ORDER BY, SQLite reads all feed rows
        # of the session through the feed order index, and a long session has
        # more than 100,000 of them. The type index finds only these rows.
        found.sort(key=entry_rows_read.FEED_ORDER)
        return tuple(aggregate_mapper.entry(row) for row in found)

    def pending_attention(self, session_id: SessionId) -> tuple[entries.SessionEntry, ...]:
        """Return the pending attention.

        Returns:
            Pending attention.

        """
        return entries.pending_attention(self.entries_of_types(session_id, entries.PENDING_ATTENTION_ENTRY_TYPES))

    def delta(
        self, session_id: SessionId, cursor: int, entry_cursor: int | None = None,
    ) -> contracts.SessionDelta:
        """Read what changed after the reader's canonical cursor and after its last entry row.

        Without an entry cursor, the reader has every entry row at or before its canonical cursor.
        A read that stopped at its content budget ends at its last complete commit, or at
        the reader's canonical cursor when it holds only late entries. Its session and actor
        rows can be newer than that commit. The next read sends them again, and a reader
        replaces them.

        Returns:
            Delta.

        """
        with self.sqlite_database.read() as connection:
            entry_read = entry_rows_read.read_after(connection, session_id, cursor, entry_cursor)
            session_row = connection.execute(
                "SELECT * FROM session_data WHERE session_id=? AND revision > ?",
                (str(session_id), cursor),
            ).fetchone()
            actor_rows = connection.execute(
                "SELECT * FROM session_data_actors WHERE session_id=? AND revision > ? ORDER BY revision",
                (str(session_id), cursor),
            ).fetchall()
            view_revision = read_model_views.revision(connection)
        return contracts.SessionDelta(
            session=None if session_row is None else aggregate_mapper.session_facts(session_row),
            actors=tuple(aggregate_mapper.actor_facts(row) for row in actor_rows),
            entries=tuple(aggregate_mapper.entry(row) for row in entry_read.rows),
            cursor=_delta_cursor(cursor, session_row, actor_rows, entry_read),
            view_revision=view_revision,
            entry_cursor=entry_read.entry_cursor,
            complete=entry_read.page_end is None,
        )

    def changed_after(self, cursor: int) -> contracts.AggregateDelta:
        """Return the changed after.

        Returns:
            Changed after.

        """
        with self.sqlite_database.read() as connection:
            session_rows = connection.execute(
                "SELECT * FROM session_data WHERE revision > ? ORDER BY revision",
                (cursor,),
            ).fetchall()
            actor_rows = connection.execute(
                "SELECT * FROM session_data_actors WHERE revision > ? ORDER BY revision",
                (cursor,),
            ).fetchall()
            view_revision = read_model_views.revision(connection)
        revisions = [int(row[REVISION_COLUMN]) for row in (*session_rows, *actor_rows)]
        return contracts.AggregateDelta(
            sessions=tuple(aggregate_mapper.session_facts(row) for row in session_rows),
            actors=tuple(aggregate_mapper.actor_facts(row) for row in actor_rows),
            cursor=max(revisions) if revisions else cursor,
            view_revision=view_revision,
        )

    def _entry_page_rows(
        self,
        session_id: SessionId,
        at: int | None,
        before: int | None,
        limit: int,
    ) -> list[sqlite3.Row]:
        # The feed is ordered by the fact that a row belongs to, then by the row. `at` is a
        # canonical cursor; `before` is the row of the oldest entry that the reader has.
        ceiling = "" if at is None else "AND commit_cursor <= ?"
        floor = "" if before is None else f"AND (commit_cursor, cursor) < ({_ROW_KEY_SQL})"
        arguments: list[str | int] = [str(session_id)]
        if at is not None:
            arguments.append(at)
        if before is not None:
            arguments.append(before)
        with self.sqlite_database.read() as connection:
            # One more than asked for: whether there is another page is the same
            # question as whether the row after this page exists.
            return connection.execute(
                "SELECT * FROM session_entries "  # noqa: S608 -- Clauses are fixed strings; values are bound.
                f"WHERE session_id=? {ceiling} {floor} ORDER BY commit_cursor DESC, cursor DESC LIMIT ?",
                (*arguments, limit + 1),
            ).fetchall()


class SqliteSessionDataRepository(
    _SqliteSessionDataWrite,
    _SqliteSessionDataAggregateRead,
    _SqliteSessionDataEntryRead,
):
    """Store and read session data in SQLite."""

    def resume_candidates(self, hidden: tuple[HarnessName, ...]) -> tuple[summaries.ResumeCandidate, ...]:
        """Read the sessions for the resume picker.

        Returns:
            The session facts, activity times and lead settings.

        """
        return session_summaries.resume_candidates(self.sqlite_database, hidden)

    def session_usage(self, hidden: tuple[HarnessName, ...]) -> tuple[summaries.SessionUsage, ...]:
        """Read the sessions for the insights page.

        Returns:
            The session facts and actor usage.

        """
        return session_summaries.session_usage(self.sqlite_database, hidden)


def _actor_rows(connection: sqlite3.Connection, session_ids: tuple[str, ...]) -> list[sqlite3.Row]:
    placeholders = ",".join("?" for _session_id in session_ids)
    return connection.execute(
        "SELECT * FROM session_data_actors "  # noqa: S608 -- Only ? placeholders vary; values are bound.
        f"WHERE session_id IN ({placeholders}) ORDER BY session_id, actor_id",
        session_ids,
    ).fetchall()


def _delta_cursor(
    cursor: int,
    session_row: sqlite3.Row | None,
    actor_rows: list[sqlite3.Row],
    entry_read: entry_rows_read.EntryRowRead,
) -> int:
    # A read that stopped at its content budget ends at its last complete commit,
    # or at the reader's cursor when it holds only late entries.
    if entry_read.page_end is not None:
        return max(cursor, entry_read.page_end)
    revisions = [int(row[REVISION_COLUMN]) for row in actor_rows]
    if session_row is not None:
        revisions.append(int(session_row[REVISION_COLUMN]))
    revisions.extend(int(row["commit_cursor"]) for row in entry_read.rows)
    # A projection can write a late entry at an old canonical cursor. The
    # reader must not move back, or it gets each later entry again.
    return max([cursor, *revisions])
