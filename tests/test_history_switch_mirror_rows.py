# Copyright (c) 2026 Zhambyl Yermagambet
"""A history switch removes the session's rows of the old history from every projection generation.

The switch sets the projection cursors of the session to 0 in all
generations, so each generation projects the session again. A retired or
candidate generation kept its mirror rows of the archived history, and a
mirror entry that is written again does not replace the old one. After a
switch to that generation, the session showed rows of the old history, in
the order of the old cursors.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from baqylau_extension_api.models import documents, record_changes, records, scopes

from domain.ids import SessionId
from repository.contract.session_data import SessionDataChanges
from repository.impl.sqlite import candidate_records, history_switch
from tests.sqlite_test_migrations import SESSION, an_entry

if TYPE_CHECKING:
    from repository.impl.sqlite.connection import SqliteDatabase

OWNER = "test.projector"
GENERATION = "generation-retired"
OTHER_SESSION = "session-other"
SCOPE = '{"kind":"session","session_id":"session-one","actor_id":"lead","harness":"codex"}'
ARCHIVED_CURSOR = 90
REPLAYED_CURSOR = 150
SWITCH_HEAD = 200
DIGEST_LENGTH = 64
DIGEST = "a" * DIGEST_LENGTH
SCHEMA = documents.SchemaRef(owner=OWNER, name="text", version=1, digest=DIGEST)
_GENERATION_SQL = (
    "INSERT INTO extension_projection_generations(generation, owner, history_revision, state, created_at, "
    "updated_at) VALUES(?, ?, 'default', 'retired', 0, 0)"
)
_CURSOR_SQL = (
    "INSERT INTO extension_projection_cursors(owner, scope, history_revision, generation, commit_cursor, "
    "updated_at) VALUES(?, ?, 'default', ?, 100, 0)"
)
_SESSION_ROWS_SQL = (
    "SELECT json_extract(scope, '$.session_id') AS session_id FROM extension_candidate_records WHERE generation=? "
    "UNION ALL SELECT session_id FROM extension_candidate_entries WHERE generation=?"
)
_ENTRY_CURSOR_SQL = "SELECT commit_cursor FROM extension_candidate_entries WHERE generation=? AND entry_id='tool-1'"


def test_switch_removes_session_mirror_rows(main: SqliteDatabase) -> None:
    """The retired generation keeps only the rows of other sessions, and projects the new history again."""
    with main.write() as connection:
        connection.execute(_GENERATION_SQL, (GENERATION, OWNER))
        connection.execute(_CURSOR_SQL, (OWNER, SCOPE, GENERATION))
        for session_id in (SESSION, OTHER_SESSION):
            candidate_records.write_candidate_changes(
                connection, GENERATION, OWNER, _archived(session_id), ARCHIVED_CURSOR,
            )

    with main.write() as connection:
        history_switch._reset_consumers(connection, SESSION, SWITCH_HEAD)  # noqa: SLF001 -- The consumer reset.

    assert _mirror_sessions(main) == [OTHER_SESSION, OTHER_SESSION]
    with main.write() as connection:
        replayed = SessionDataChanges(entries=(replace(an_entry("tool-1"), commit_cursor=REPLAYED_CURSOR),))
        candidate_records.write_candidate_changes(connection, GENERATION, OWNER, replayed, REPLAYED_CURSOR)
    with main.read() as connection:
        assert connection.execute(_ENTRY_CURSOR_SQL, (GENERATION,)).fetchone()["commit_cursor"] == REPLAYED_CURSOR


def _archived(session_id: str) -> SessionDataChanges:
    """Build one mirror record and one mirror entry of a session from the archived history.

    Returns:
        The changes of one projection commit.

    """
    entry_id = "tool-1" if session_id == SESSION else f"tool-{session_id}"
    entry = replace(an_entry(entry_id), session_id=SessionId(session_id), commit_cursor=ARCHIVED_CURSOR)
    note = record_changes.PutRecord(
        key=records.RecordKey(
            owner=OWNER,
            collection=f"{OWNER}.notes",
            scope=scopes.SessionScope(session_id=session_id, actor_id="lead", harness="codex"),
            key="note",
        ),
        expected_revision=0,
        summary="archived",
        document=documents.EncodedDocument(schema_ref=SCHEMA, json_text='"archived"'),
    )
    return SessionDataChanges(entries=(entry,), records=(note,))


def _mirror_sessions(main: SqliteDatabase) -> list[str]:
    with main.read() as connection:
        rows = connection.execute(_SESSION_ROWS_SQL, (GENERATION, GENERATION)).fetchall()
    return [row["session_id"] for row in rows]
