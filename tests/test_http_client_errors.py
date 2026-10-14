# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a bad value from the caller gets a 4xx answer, not a 500."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from fastapi import HTTPException

from api.application import preference_global_write_routes
from api.application.models.preferences.hide_directory_request import HideDirectoryRequest
from tests import http_test_assets, http_test_controls, http_test_server_runtime

SESSION_PATH = "/api/sessions/session-one/application"
NEW_SESSION_DRAFTS = "/api/application/new-session-drafts"
TOO_LARGE_FOR_SQLITE = "99999999999999999999"


def test_draft_sequence_must_be_a_finite_number() -> None:
    """Refuse a draft sequence that is not finite.

    An infinite sequence won every later stale check, so no later draft saved,
    and the application frame sent it as null, which the dashboard refuses.
    """
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        infinite = http_test_controls.post(
            server, NEW_SESSION_DRAFTS, {"working_directory": "/work", "text": "old", "sequence": float("inf")},
        )
        not_a_number = http_test_controls.post(
            server, f"{SESSION_PATH}/composer-draft", {"text": "x", "origin": "tab", "sequence": float("nan")},
        )
        later = http_test_controls.post(
            server, NEW_SESSION_DRAFTS, {"working_directory": "/work", "text": "new", "sequence": 1_800_000_000_000},
        )
    assert (infinite.status, not_a_number.status) == (HTTPStatus.BAD_REQUEST, HTTPStatus.BAD_REQUEST)
    assert later.body.json == {"saved": True}


def test_caller_conflict_is_not_internal() -> None:
    """Answer an unknown view mode with 400 and an answered question with 409."""
    answers: dict[str, http_test_controls.JsonValue] = {
        "attention_id": "attention-one", "origin": "tab-1", "answers": [{"selected": ["a"], "other": ""}],
    }
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        view_mode = http_test_controls.post(server, f"{SESSION_PATH}/view-mode", {"view_mode": "bogus"})
        # The question was answered in the terminal while the browser saved its draft.
        dialog = http_test_controls.post(server, f"{SESSION_PATH}/dialog-draft", answers)
    assert (view_mode.status, dialog.status) == (HTTPStatus.BAD_REQUEST, HTTPStatus.CONFLICT)
    assert dialog.body.json == {"error": "attention is no longer pending"}


class _LiveDirectory:
    def hide_directory(self, _working_directory: str) -> None:
        message = "cannot hide a directory with an active session"
        raise ValueError(message)


def test_hiding_a_live_directory_is_a_conflict() -> None:
    """Answer a hide request for a directory with an active session with 409."""
    with pytest.raises(HTTPException) as refusal:
        preference_global_write_routes.hide_directory(
            HideDirectoryRequest(working_directory="/work"), _LiveDirectory(),  # type: ignore[arg-type]
        )
    assert refusal.value.status_code == HTTPStatus.CONFLICT


@pytest.mark.parametrize(
    "path",
    [
        "/api/harnesses/claude_code/catalog?working_directory=/work/a%00b",
        "/api/resumable-sessions?working_directory=/work/a%00b",
        "/static/build/assets/a%00b.js",
    ],
)
def test_a_nul_byte_in_a_path_value_is_refused(path: str) -> None:
    """Refuse a NUL byte in a path value before `Path.resolve()` raises."""
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        status, _, _ = http_test_controls.get(server, path)
    assert HTTPStatus.BAD_REQUEST <= status < HTTPStatus.INTERNAL_SERVER_ERROR


def test_nul_byte_in_launch_directory_is_refused() -> None:
    """Refuse a launch into a directory with a NUL byte before a launcher runs."""
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        launch = http_test_controls.post(
            server, "/api/sessions", {"harness": "claude_code", "working_directory": "/work/a\u0000b"},
        )
    assert launch.status == HTTPStatus.BAD_REQUEST


@pytest.mark.parametrize(
    "path",
    [
        f"/sessionData/session-one/entries?at={TOO_LARGE_FOR_SQLITE}",
        f"/sessionData/session-one/entries?before={TOO_LARGE_FOR_SQLITE}",
        f"/api/diagnostics/report?through_raw_event={TOO_LARGE_FOR_SQLITE}",
        '/api/extension-terminal/views/x/y?scope={"kind":"installation"}&columns=10&rows=10&block=-1',
    ],
)
def test_an_out_of_range_query_value_is_refused(path: str) -> None:
    """Refuse a cursor that SQLite cannot hold and a block that is not an identifier."""
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        status, _, _ = http_test_controls.get(server, path)
    assert status == HTTPStatus.BAD_REQUEST
