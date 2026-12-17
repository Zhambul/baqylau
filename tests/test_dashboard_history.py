# Copyright (c) 2026 Zhambyl Yermagambet
"""Check actor history, live positions, and command output on demand."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.sessiondata import entry_routes
from app.provider_session_storage import session_data
from domain import content, entry_base, entry_lifecycle, entry_shells, ids
from domain.errors import UnknownReferenceError
from repository.contract.session_data import SessionDataChanges
from tests import canonical_sessiondata_api_entries as fixtures, canonical_sessiondata_api_updates as updates
from tests.canonical_sessiondata_api_values import LEAD, SESSION

if TYPE_CHECKING:
    from repository.impl.sqlite.session_data import SqliteSessionDataRepository

CHILD = ids.ActorId("child")
RESULT_ID = ids.CanonicalEventId("shell/one")
OUTPUT = "first\nsecond\n"


def _write_history(store: SqliteSessionDataRepository) -> None:
    updates.apply_snapshot(store, 1)
    assignment = ids.AssignmentId("assignment")
    start = fixtures.entry(entry_lifecycle.AssignmentStartedBody(assignment), entry_id=ids.CanonicalEventId("start"))
    end = fixtures.entry(entry_lifecycle.AssignmentFinishedBody(assignment), entry_id=ids.CanonicalEventId("end"))
    result = fixtures.entry(
        entry_shells.ShellFinishedBody(
            ids.ShellId("one"), entry_base.RunState.SUCCEEDED, 0, content.TextContent(OUTPUT),
        ),
        entry_id=RESULT_ID,
    )
    child_rows = tuple(replace(row, actor_id=CHILD, parent_actor_id=LEAD) for row in (start, result, end))
    store.apply(SESSION, SessionDataChanges(entries=child_rows), 2)
    updates.apply_prompt(store, 3, entry_id_text="later")


def test_actor_pages_and_live_position(session_data_store: SqliteSessionDataRepository) -> None:
    """Keep assignment rows, order within a fact, and the full session stream position."""
    store = session_data_store
    _write_history(store)
    lead = store.entries_page(SESSION, actor_id=LEAD, at=2, limit=1)
    assert lead.has_more
    assert [row.entry_id for row in lead.entries] == ["end"]
    older = store.entries_page(SESSION, actor_id=LEAD, at=2, before=lead.oldest_cursor)
    assert [row.entry_id for row in older.entries] == ["start"]
    assert not older.has_more

    child = store.entries_page(SESSION, actor_id=CHILD, at=3)
    assert [row.entry_id for row in child.entries] == ["start", RESULT_ID, "end"]
    all_rows = store.entries_page(SESSION)
    assert child.entry_cursor == all_rows.entries[-1].cursor > child.entries[-1].cursor
    assert not store.delta(SESSION, 3, child.entry_cursor).entries
    empty = store.entries_page(SESSION, actor_id=ids.ActorId("unknown"), at=3)
    assert not empty.entries and not empty.has_more
    assert empty.entry_cursor == child.entry_cursor


def test_history_defers_only_requested_shell_results(session_data_store: SqliteSessionDataRepository) -> None:
    """A compact page keeps the outcome. A full page and a result request give the same output."""
    _write_history(session_data_store)
    app = FastAPI()
    app.include_router(entry_routes.router)
    app.dependency_overrides[session_data] = lambda: session_data_store
    with TestClient(app) as client:
        path = f"/sessionData/{SESSION}"
        full = client.get(f"{path}/entries").json()
        assert "entry_cursor" not in full
        body = full["items"][1]["body"]
        assert body["result"]["text"] == OUTPUT
        assert "deferred_result_lines" not in body
        page = client.get(f"{path}/entries?actor_id=child&at=3&include_shell_results=false").json()
        assert [item["entry_id"] for item in page["items"]] == ["start", RESULT_ID, "end"]
        assert page["entry_cursor"] == full["items"][-1]["cursor"]
        compact = page["items"][1]["body"]
        assert compact == {**body, "result": None, "deferred_result_lines": 3}
        result = client.get(f"{path}/shell-result", params={"entry_id": RESULT_ID})
        assert result.json() == body["result"]


def test_result_requires_a_finished_shell_in_this_session(session_data_store: SqliteSessionDataRepository) -> None:
    """The result lookup must check both the session and the entry type."""
    _write_history(session_data_store)
    with pytest.raises(UnknownReferenceError):
        entry_routes.shell_result("another", RESULT_ID, session_data_store)
    with pytest.raises(UnknownReferenceError):
        entry_routes.shell_result(SESSION, ids.CanonicalEventId("later"), session_data_store)
