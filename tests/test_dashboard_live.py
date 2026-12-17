# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the live browser connection and the initial view."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, WebSocketDisconnect, status
from fastapi.testclient import TestClient

from api.extensions.change_routes import change_stream
from api.sessiondata import live, session_routes, stream_dependencies, stream_session_updates
from api.sessiondata.stream_global_models import GlobalFrameSources
from api.sessiondata.stream_session_models import SessionFrameState, SessionStreamServices
from core.change_signal import ChangeSignal
from dashboard.services.application_updates import ApplicationUpdateState
from domain.composer import ComposerDraft
from repository.impl.sqlite import session_entry_rows
from repository.impl.sqlite.workspace import SqliteSessionWorkspaceRepository
from tests import canonical_sessiondata_api_stream_models as fixtures, canonical_sessiondata_api_updates as updates
from tests.canonical_sessiondata_api_values import SESSION

if TYPE_CHECKING:
    from repository.impl.sqlite.session_data import SqliteSessionDataRepository

ORIGIN = {"origin": "http://testserver"}


def _client(store: SqliteSessionDataRepository) -> TestClient:
    app = FastAPI()
    app.include_router(live.router)
    audit = fixtures.SilentAudit()
    overview = GlobalFrameSources(store, audit, "test", fixtures.ApplicationSnapshots(), ApplicationUpdateState())
    session = SessionStreamServices(store, audit, fixtures.SessionApplicationSnapshots())
    app.dependency_overrides[stream_dependencies.global_stream_sources] = lambda: overview
    app.dependency_overrides[stream_dependencies.session_stream_services] = lambda: session
    app.dependency_overrides[change_stream] = lambda: None
    return TestClient(app)


def test_shared_connection(session_data_store: SqliteSessionDataRepository) -> None:
    """Open and close a session reader while the list stays connected."""
    updates.apply_snapshot(session_data_store, 1)
    updates.apply_prompt(session_data_store, 2)
    with _client(session_data_store) as client, client.websocket_connect("/api/live", headers=ORIGIN) as socket:
        socket.send_json({"id": 1, "kind": "global", "cursor": 2})
        assert socket.receive_text().startswith("1\nevent: ready")
        assert socket.receive_text().startswith("1\nevent: application")
        socket.send_json({"id": 2, "kind": "session", "session_id": SESSION, "cursor": 1})
        messages = [socket.receive_text(), socket.receive_text()]
        assert any(frame.startswith("2\nid: 2\nevent: sessionData") for frame in messages)
        assert any(frame.startswith("2\nevent: application") for frame in messages)
        socket.send_json({"id": 2, "kind": "close"})
        socket.send_json({"id": 3, "kind": "session", "session_id": SESSION, "cursor": 2})
        assert socket.receive_text().startswith("3\nevent: application")


def test_reject_other_origins_and_invalid_commands(session_data_store: SqliteSessionDataRepository) -> None:
    """Reject cross-origin handshakes, writes and out-of-range cursors."""
    with _client(session_data_store) as client:
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/live", headers={"origin": "https://other"}):
            pytest.fail("Accepted another origin")
        for command in ('{"kind":"send","id":1}', '{"kind":"global","id":2,"cursor":-1}'):
            with client.websocket_connect("/api/live", headers=ORIGIN) as socket:
                socket.send_text(command)
                with pytest.raises(WebSocketDisconnect) as failure:
                    socket.receive_text()
                assert failure.value.code == status.WS_1008_POLICY_VIOLATION


def test_session_and_page_do_not_wait_for_git(session_data_store: SqliteSessionDataRepository) -> None:
    """Take only the requested rows at the session cursor. Read Git separately."""
    updates.apply_snapshot(session_data_store, 1)
    updates.apply_prompt(session_data_store, 2)
    storage = Mock()
    storage.find.return_value = None
    repositories = Mock()
    repositories.project_directory.return_value = "/work"
    terminal = Mock()
    terminal.shown_window.return_value = "window-one"
    sources = session_routes.SnapshotSources(terminal, repositories, storage)
    view = session_routes.session_view(SESSION, session_data_store, sources, session_routes.SessionViewQuery(limit=1))
    assert view.snapshot.cursor == view.page.entries[0].commit_cursor
    assert view.snapshot.repository is None
    assert view.snapshot.live and view.snapshot.window_id == "window-one"
    repositories.recent_status.assert_not_called()


def test_a_draft_commit_wakes_its_reader(
    session_data_store: SqliteSessionDataRepository, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A draft commit signals the waiting reader before the next terminal poll."""
    signal = ChangeSignal()
    session_data_store.sqlite_database.changes = signal
    workspace = SqliteSessionWorkspaceRepository(session_data_store.sqlite_database)
    initial = fixtures.SessionApplicationSnapshots().snapshot(SESSION)
    service = Mock()
    service.snapshot.return_value = replace(initial, composer=replace(initial.composer, draft=None))
    state = SessionFrameState(0, initial, 0, changes=signal)
    monkeypatch.setattr(stream_session_updates, "APPLICATION_POLL_SECONDS", 60)

    async def read() -> str:
        with signal.subscribe(lambda change: SESSION in change.workspaces) as changed:
            result = stream_session_updates.next_application_frame(service, SESSION, state, changed)
            workspace.save_composer_draft(SESSION, ComposerDraft("new", "device", 2000))
            return await asyncio.wait_for(result, 2)

    assert "event: application" in asyncio.run(read())


def test_reconnect_can_request_a_snapshot_for_a_large_gap(
    session_data_store: SqliteSessionDataRepository, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Replace a large backlog with a reset only for a reader that requested it."""
    updates.apply_snapshot(session_data_store, 1)
    updates.apply_prompt(session_data_store, 2, entry_id_text="first")
    updates.apply_prompt(session_data_store, 3, entry_id_text="last")
    monkeypatch.setattr(session_entry_rows, "PAGE_CONTENT_BYTES", 1)
    with _client(session_data_store) as client, client.websocket_connect("/api/live", headers=ORIGIN) as socket:
        watch = {"kind": "session", "session_id": SESSION, "after_entry": 0, "reset_on_backlog": True}
        socket.send_json({**watch, "id": 1, "cursor": 1})
        assert socket.receive_text().startswith("1\nevent: backlog\n")
        socket.send_json({**watch, "id": 2, "cursor": 2, "after_entry": 1})
        assert socket.receive_text().startswith("2\nid: 3\nevent: sessionData")
