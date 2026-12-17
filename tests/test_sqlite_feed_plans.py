# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the feed rows of a summary or of one extension owner through an index, not through the full feed.

The feed table holds every row of every session, with large payload pages. A
statement that scans it takes seconds on a real database. Inside a write
transaction, hook and telemetry writes wait for that time.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from repository.contract.projection_generations import GenerationState
from repository.impl.sqlite.projection_generations import SqliteProjectionGenerationRepository
from tests import (
    sqlite_domain_dependencies as domain_dependencies,
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
    sqlite_test_migrations,
)

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable

OWNER = "test.owner"
SUMMARY_READS = ("visible", "read", "resume_candidates")
NEWEST_TIME_SEEK = "SEARCH entry USING COVERING INDEX index_session_entries_activity (session_id=?)"
A_SESSION = domain_dependencies.session_state.SessionFacts(
    session_id=sqlite_test_migrations.SESSION,
    harness=sqlite_test_migrations.HARNESS,
    state=domain_dependencies.lifecycle.LifecycleState.RUNNING,
    working_directory="/work",
    started_at=1.0,
    lead_actor_id=domain_dependencies.domain_ids.ActorId(sqlite_test_migrations.LEAD_ACTOR_ID_TEXT),
)


def test_session_summaries_use_a_covering_index(main: repository_dependencies.SqliteDatabase) -> None:
    """The newest cursor and time of each session come from one index seek each.

    Before, one query with both MAX values read every feed row of the
    session, and the engine ran it on each pass.
    """
    store = test_dependencies.SqliteSessionDataRepository(main)
    store.apply(sqlite_test_migrations.SESSION, repository_dependencies.SessionDataChanges(session=A_SESSION), 1)

    plans = _feed_plans(main, partial(_read_summaries, store))

    summaries = [plan for statement, plan in plans.items() if "MAX(" in statement]
    assert len(summaries) == len(SUMMARY_READS)
    assert all("SCAN session_entries" not in plan for plan in summaries)
    assert all(NEWEST_TIME_SEEK in plan for plan in summaries)
    # Insights need only the usage stored for each actor.
    assert not _feed_plans(main, partial(store.session_usage, ()))


def test_owner_rows_are_found_by_index(main: repository_dependencies.SqliteDatabase) -> None:
    """A settle and a switch hold the write lock, so they find the owner's feed rows by the owner index."""
    generations = SqliteProjectionGenerationRepository(main)
    candidate = generations.create(OWNER, "default").generation

    plans = _feed_plans(main, partial(_settle_and_switch, generations, candidate))

    scans = [plan for plan in plans.values() if "SCAN session_entries" in plan]
    assert plans
    assert not scans


def test_stream_reads_find_new_rows_by_index(main: repository_dependencies.SqliteDatabase) -> None:
    """Each read of a session stream starts its index range at the reader's position.

    Before, one condition with OR let SQLite use only the session id, so each
    read after a change notice went through every feed row of the session.
    """
    session = sqlite_test_migrations.SESSION
    store = test_dependencies.SqliteSessionDataRepository(main)
    entry = sqlite_test_migrations.an_entry("entry-one")
    store.apply(session, repository_dependencies.SessionDataChanges(entries=(entry,)), 2)
    read = store.delta(session, 1)

    plans = _feed_plans(main, partial(store.delta, session, read.cursor, read.entry_cursor))

    assert plans
    assert all(">?" in plan for plan in plans.values()), plans


def _read_summaries(store: test_dependencies.SqliteSessionDataRepository) -> None:
    store.visible()
    store.resume_candidates(())
    store.read(sqlite_test_migrations.SESSION)


def _settle_and_switch(generations: SqliteProjectionGenerationRepository, candidate: str) -> None:
    generations.settle(candidate, GenerationState.READY)
    generations.switch(candidate)


def _feed_plans(main: repository_dependencies.SqliteDatabase, run: Callable[[], object]) -> dict[str, str]:
    statements: list[str] = []
    with main.read() as connection:
        connection.set_trace_callback(statements.append)
    run()
    with main.read() as connection:
        connection.set_trace_callback(None)
        return {
            " ".join(statement.split()): _plan(connection, statement)
            for statement in statements
            if "session_entries" in statement and not statement.startswith(("BEGIN", "COMMIT"))
        }


def _plan(connection: sqlite3.Connection, statement: str) -> str:
    rows = connection.execute(f"EXPLAIN QUERY PLAN {statement}").fetchall()
    return " | ".join(str(row["detail"]) for row in rows)


def test_actor_pages_seek_to_the_actor_and_its_assignments(main: repository_dependencies.SqliteDatabase) -> None:
    """Even a child with no recent rows needs only two ordered index reads."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    session = sqlite_test_migrations.SESSION
    actor = A_SESSION.lead_actor_id
    for before in (None, 42):
        plans = _feed_plans(main, partial(store.entries_page, session, actor_id=actor, at=100, before=before))
        feed = next(plan for query, plan in plans.items() if "UNION ALL" in query)
        assert "index_session_entries_actor " in feed
        assert "index_session_entries_assignments " in feed
        assert "TEMP B-TREE" not in feed
        if before is None:
            position = next(plan for query, plan in plans.items() if "MAX(cursor)" in query)
            assert "COVERING INDEX index_session_entries_session " in position
