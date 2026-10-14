# Copyright (c) 2026 Zhambyl Yermagambet
"""Clear the core read model for a rebuild, keep the projected rows, and reset each open view."""

from __future__ import annotations

from baqylau_extension_api.models import scopes

from domain import entries, entry_extensions
from repository.contract.extension_projections import ProjectionCommit
from repository.impl.sqlite.extension_projections import SqliteExtensionProjectionRepository
from tests import (
    sqlite_domain_dependencies as domain_dependencies,
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
    sqlite_test_migrations,
)

SESSION = sqlite_test_migrations.SESSION
OWNER = "test.owner"
HISTORY = "default"
GENERATION = "default"
FACT_CURSOR = 7
DIGEST_LENGTH = 64
SCOPE = scopes.SessionScope(
    session_id=SESSION, actor_id=sqlite_test_migrations.LEAD_ACTOR_ID_TEXT, harness=sqlite_test_migrations.HARNESS,
)
PROJECTED_ENTRY = entries.SessionEntry(
    entry_id=domain_dependencies.domain_ids.CanonicalEventId("projected-card"),
    session_id=SESSION,
    actor_id=domain_dependencies.domain_ids.ActorId(sqlite_test_migrations.LEAD_ACTOR_ID_TEXT),
    parent_actor_id=None,
    turn_id=None,
    occurred_at=1.0,
    summary="Card",
    body=entry_extensions.ExtensionEntryBody(
        owner=OWNER,
        entry_type=f"{OWNER}.card",
        source_event_id=domain_dependencies.domain_ids.CanonicalEventId("fact-7"),
        schema_ref=entry_extensions.ExtensionSchemaIdentity(
            owner=OWNER, name="text", version=1, digest="a" * DIGEST_LENGTH,
        ),
        document='"card"',
    ),
)


def test_clear_keeps_projected_rows(main: repository_dependencies.SqliteDatabase) -> None:
    """A rebuild replays core facts only, so it keeps the rows that a projector wrote.

    The projector's cursor says that its rows exist, so no pass writes them again.
    """
    store = test_dependencies.SqliteSessionDataRepository(main)
    projections = SqliteExtensionProjectionRepository(main)
    projections.apply_projection(ProjectionCommit(
        owner=OWNER, scope=SCOPE, history_revision=HISTORY, generation=GENERATION, commit_cursor=FACT_CURSOR,
        changes=repository_dependencies.SessionDataChanges(entries=(PROJECTED_ENTRY,)), session_id=SESSION,
    ))

    store.clear()

    kept = [entry.entry_id for entry in store.entries_page(SESSION, limit=10).entries]
    assert kept == [PROJECTED_ENTRY.entry_id]
    assert projections.committed_cursor(OWNER, SCOPE, HISTORY, GENERATION) == FACT_CURSOR


def test_clear_resets_open_views(main: repository_dependencies.SqliteDatabase) -> None:
    """The replayed rows get new row cursors, so a clear tells each open view to read again."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    store.apply(
        SESSION,
        repository_dependencies.SessionDataChanges(entries=(sqlite_test_migrations.an_entry("core-entry"),)),
        FACT_CURSOR,
    )
    before = store.delta(SESSION, 0).view_revision

    store.clear()

    assert store.delta(SESSION, 0).view_revision == before + 1
