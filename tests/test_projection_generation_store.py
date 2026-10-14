# Copyright (c) 2026 Zhambyl Yermagambet
"""Start a switched generation at the switch, and release the rows of a failed generation."""

from __future__ import annotations

import pytest
from baqylau_extension_api.models import documents, record_changes, records, scopes

from domain.ids import SessionId
from repository.contract.extension_projections import ProjectionCommit
from repository.contract.pending_scope_query import PendingScopeQuery
from repository.contract.projection_generations import GenerationState, ProjectionSwitchError
from repository.impl.sqlite.extension_projections import SqliteExtensionProjectionRepository
from repository.impl.sqlite.projection_generations import SqliteProjectionGenerationRepository
from tests import sqlite_repository_dependencies as repository_dependencies

OWNER = "test.owner"
HISTORY = "default"
OLD_SESSION = "session-a"
NEW_SESSION = "session-b"
DIGEST_LENGTH = 64
DIGEST = "a" * DIGEST_LENGTH
SCHEMA = documents.SchemaRef(owner=OWNER, name="text", version=1, digest=DIGEST)
NOTE = record_changes.PutRecord(
    key=records.RecordKey(
        owner=OWNER,
        collection=f"{OWNER}.notes",
        scope=scopes.SessionScope(session_id=OLD_SESSION, actor_id="lead", harness="codex"),
        key="note",
    ),
    expected_revision=0,
    summary="note",
    document=documents.EncodedDocument(schema_ref=SCHEMA, json_text='"note"'),
)
_FACT_SQL = (
    "INSERT INTO canonical_events(event_id, schema_version, event_type, session_id, actor_id, harness, "
    "accepted_at, payload) VALUES(?, 1, 'session.started', ?, 'lead', 'codex', 1, '{}')"
)
_GENERATION_ROWS_SQL = (
    "SELECT (SELECT COUNT(*) FROM extension_candidate_records WHERE generation=:generation) "
    "+ (SELECT COUNT(*) FROM extension_projection_cursors WHERE generation=:generation) "
    "+ (SELECT COUNT(*) FROM extension_consumer_marks WHERE generation=:generation) AS kept"
)
_OWNER_MARKS_SQL = "SELECT COUNT(*) AS marks FROM extension_consumer_marks WHERE owner=?"


def test_switch_projects_a_scope_born_after_it(main: repository_dependencies.SqliteDatabase) -> None:
    """A fact of a new scope between the switch and the first live pass is projected.

    The floor of the switched generation is the head at the switch, not the
    head at its first live pass.
    """
    projections = SqliteExtensionProjectionRepository(main)
    generations = SqliteProjectionGenerationRepository(main)
    old = _fact(main, OLD_SESSION)
    candidate = generations.create(OWNER, HISTORY).generation
    projections.apply_projection(_commit(candidate, old, repository_dependencies.SessionDataChanges()))
    generations.settle(candidate, GenerationState.READY)
    generations.switch(candidate)

    _fact(main, NEW_SESSION)
    projections.ensure_floor(OWNER, HISTORY, candidate)

    assert _pending(projections, candidate) == (_scope(NEW_SESSION),)


def test_first_switch_deletes_the_owner_marks(main: repository_dependencies.SqliteDatabase) -> None:
    """The first switch moves the default cursors to a named generation, so no mark of the owner stays."""
    projections = SqliteExtensionProjectionRepository(main)
    generations = SqliteProjectionGenerationRepository(main)
    old = _fact(main, OLD_SESSION)
    projections.apply_projection(_commit(HISTORY, old, repository_dependencies.SessionDataChanges()))
    assert _pending(projections, HISTORY) == ()
    candidate = generations.create(OWNER, HISTORY).generation
    projections.apply_projection(_commit(candidate, old, repository_dependencies.SessionDataChanges()))
    generations.settle(candidate, GenerationState.READY)

    generations.switch(candidate)

    with main.read() as connection:
        assert connection.execute(_OWNER_MARKS_SQL, (OWNER,)).fetchone()["marks"] == 0


def test_failed_generation_releases_its_rows(main: repository_dependencies.SqliteDatabase) -> None:
    """A failed generation can never become live or build again, so its mirror rows, cursors, and marks go."""
    projections = SqliteExtensionProjectionRepository(main)
    generations = SqliteProjectionGenerationRepository(main)
    candidate = generations.create(OWNER, HISTORY).generation
    projections.apply_projection(_commit(
        candidate, _fact(main, OLD_SESSION), repository_dependencies.SessionDataChanges(records=(NOTE,)),
    ))
    assert _pending(projections, candidate) == ()

    generations.settle(candidate, GenerationState.FAILED, diagnostic='{"code":"x","message":"projector raised"}')

    failed = generations.read(candidate)
    assert failed is not None
    assert failed.comparison is not None
    assert (failed.state, failed.comparison.candidate_records) == (GenerationState.FAILED, 1)
    with pytest.raises(ProjectionSwitchError):
        generations.switch(candidate)
    with main.read() as connection:
        assert connection.execute(_GENERATION_ROWS_SQL, {"generation": candidate}).fetchone()["kept"] == 0


def _pending(projections: SqliteExtensionProjectionRepository, generation: str) -> tuple[scopes.ExtensionScope, ...]:
    return projections.pending_scopes(PendingScopeQuery(
        owner=OWNER, scope_kinds=frozenset(("session",)), history_revision=HISTORY, generation=generation, limit=10,
    ))


def _fact(main: repository_dependencies.SqliteDatabase, session_id: str) -> int:
    with main.write() as connection:
        cursor = connection.execute(_FACT_SQL, (f"fact-{session_id}", session_id))
    return int(cursor.lastrowid or 0)


def _scope(session_id: str) -> scopes.SessionScope:
    return scopes.SessionScope(session_id=session_id, actor_id="lead", harness="codex")


def _commit(
    generation: str, cursor: int, changes: repository_dependencies.SessionDataChanges,
) -> ProjectionCommit:
    return ProjectionCommit(
        owner=OWNER, scope=_scope(OLD_SESSION), history_revision=HISTORY, generation=generation,
        commit_cursor=cursor, changes=changes, session_id=SessionId(OLD_SESSION),
    )
