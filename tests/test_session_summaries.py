# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the fields and the cost of the session list queries."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import Mock

from app.services.resume import ResumableSessionService
from domain import actor_state, ids, messaging, usage
from repository.contract import session_data, session_summaries as summaries
from terminal.adapter import TerminalAdapter
from terminal.models.values import SESSION_WINDOW_TAG
from tests import canonical_sessiondata_api_values as fixture, fake_terminal, sqlite_test_migrations

if TYPE_CHECKING:
    from repository.impl.sqlite.session_data import SqliteSessionDataRepository

CHILD = replace(
    fixture.ACTOR,
    actor_id=ids.ActorId("child"),
    role=messaging.ActorRole.CHILD,
    model=None,
    effort=None,
    usage=actor_state.ActorUsage(usage.TokenUsage(output_tokens=9), Decimal("0.12")),
)


def test_lead_settings_and_usage_for_each_actor(session_data_store: SqliteSessionDataRepository) -> None:
    """A child sorts before the lead. A later entry has an earlier activity time."""
    newest = replace(sqlite_test_migrations.an_entry("newest"), occurred_at=fixture.LATEST_ACTIVITY_TIME)
    later = replace(sqlite_test_migrations.an_entry("later"), occurred_at=fixture.ENTRY_TIME)
    changes = session_data.SessionDataChanges(
        session=fixture.FACTS, actors=(fixture.ACTOR, CHILD), entries=(newest, later),
    )
    session_data_store.apply(fixture.SESSION, changes, 1)

    assert session_data_store.resume_candidates(()) == (
        summaries.ResumeCandidate(
            fixture.FACTS, fixture.LATEST_ACTIVITY_TIME, fixture.ACTOR.model, fixture.ACTOR.effort,
        ),
    )
    assert fixture.ACTOR.model is not None
    expected = summaries.SessionUsage(fixture.FACTS, (
        summaries.ActorUsageSummary(None, CHILD.usage),
        summaries.ActorUsageSummary(fixture.ACTOR.model.name, fixture.ACTOR.usage),
    ))
    assert session_data_store.session_usage(()) == (expected,)
    hidden = (fixture.FACTS.harness,)
    assert session_data_store.resume_candidates(hidden) == ()
    assert session_data_store.session_usage(hidden) == ()


def test_session_without_actors_or_entries(session_data_store: SqliteSessionDataRepository) -> None:
    """A new session can have no actors or entries."""
    changes = session_data.SessionDataChanges(session=fixture.FACTS)
    session_data_store.apply(fixture.SESSION, changes, 1)

    expected = summaries.ResumeCandidate(fixture.FACTS, None, None, None)
    assert session_data_store.resume_candidates(()) == (expected,)
    assert session_data_store.session_usage(()) == (summaries.SessionUsage(fixture.FACTS, ()),)


def test_window_checks_only_read_possible_owners() -> None:
    """Skip stored sessions with no matching window tag. Check the stored window of each owner."""
    window = fake_terminal.window("new", tags={SESSION_WINDOW_TAG: fixture.SESSION})
    sessions = Mock(wraps=fake_terminal.FakeSessions({fixture.SESSION: "old"}))
    terminal = TerminalAdapter(fake_terminal.FakeTerminal((window,)).plugin(), sessions)

    assert not terminal.shown_sessions((ids.SessionId("closed"), fixture.SESSION))
    sessions.find.assert_called_once_with(fixture.SESSION)


def test_resume_filters_before_the_limit(session_data_store: SqliteSessionDataRepository) -> None:
    """Resolve a shared directory once. Select the most recent session that matches the search."""
    directory = fixture.WORKING_DIRECTORY
    _add_sessions(session_data_store)
    repositories = Mock()
    repositories.canonical_directory.return_value = directory
    terminal = TerminalAdapter(fake_terminal.FakeTerminal().plugin(), fake_terminal.FakeSessions())
    service = ResumableSessionService(session_data_store, terminal, repositories, result_limit=1)

    assert [row.title for row in service.sessions_for(directory, " Match ")] == ["Last MATCH"]
    repositories.canonical_directory.assert_called_once_with(directory)


def _add_sessions(session_data_store: SqliteSessionDataRepository) -> None:
    for cursor, title in enumerate(("First match", "Last MATCH", "Other"), 1):
        session = replace(
            fixture.FACTS,
            session_id=ids.SessionId(str(cursor)),
            title=title,
            started_at=float(cursor),
        )
        session_data_store.apply(session.session_id, session_data.SessionDataChanges(session=session), cursor)
