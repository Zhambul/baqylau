# Copyright (c) 2026 Zhambyl Yermagambet
"""Project a session again after a history switch, also when its new heads are below the projector's mark."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.contract.extension_projections import ProjectionCommit
from repository.contract.history_reprocessing import ReprocessingState
from repository.contract.pending_scope_query import PendingScopeQuery
from repository.contract.session_data import SessionDataChanges
from repository.impl.sqlite.extension_projections import SqliteExtensionProjectionRepository
from tests.extension_host import history_reprocessing_fixture as fixture

if TYPE_CHECKING:
    from pathlib import Path

    from baqylau_extension_api.models.scopes import ExtensionScope

    from repository.impl.sqlite.connection import SqliteDatabase

OWNER = "test.projector"
DEFAULT = "default"
_HEAD_SQL = "SELECT head_cursor FROM canonical_scope_heads WHERE history_revision='default' AND scope=?"


def test_switch_back_projects_the_session_again(tmp_path: Path) -> None:
    """The archived facts have cursors below the mark, so the switch deletes the marks with the cursors."""
    case = fixture.switched(tmp_path).case
    projections = SqliteExtensionProjectionRepository(case.database)
    scopes = _pending(projections)
    for scope in scopes:
        projections.apply_projection(ProjectionCommit(
            owner=OWNER, scope=scope, history_revision=DEFAULT, generation=DEFAULT,
            commit_cursor=_head(case.database, scope), changes=SessionDataChanges(),
        ))
    assert scopes
    assert _pending(projections) == ()
    archive = case.archive()

    case.histories.settle(archive.history_revision, ReprocessingState.SWITCHING)
    case.replay().switch(archive)

    assert sorted(_names(_pending(projections))) == sorted(_names(scopes))


def _pending(projections: SqliteExtensionProjectionRepository) -> tuple[ExtensionScope, ...]:
    return projections.pending_scopes(PendingScopeQuery(
        owner=OWNER, scope_kinds=frozenset(("session",)), history_revision=DEFAULT, generation=DEFAULT, limit=100,
    ))


def _head(database: SqliteDatabase, scope: ExtensionScope) -> int:
    with database.read() as connection:
        row = connection.execute(_HEAD_SQL, (scope.model_dump_json(),)).fetchone()
    return int(row["head_cursor"])


def _names(scopes: tuple[ExtensionScope, ...]) -> list[str]:
    return [scope.model_dump_json() for scope in scopes]
