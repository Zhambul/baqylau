# Copyright (c) 2026 Zhambyl Yermagambet
"""Insights and the resume picker take the sessions on screen from one new terminal read.

A terminal read for each stored session made the insights page wait about one
second in a store of 200 sessions, and longer when the terminal was busy. The
last read of the engine is not enough: it can show a window that closed after
it, and a busy computer makes it older than one second.
"""

from __future__ import annotations

import http
from typing import TYPE_CHECKING

from app import provider_terminal
from domain.ids import WindowId
from harness.models.session import Session
from terminal.adapter import TerminalAdapter
from terminal.models import values
from tests import fake_terminal, http_test_assets, http_test_controls, http_test_server_runtime as runtime
from tests.harness_names import CODEX_HARNESS

if TYPE_CHECKING:
    from tests.http_test_requests import HttpGetResponse
    from tests.provider_graph import ProviderGraph

WINDOW = "window-one"
OTHER_SESSION = "session-two"
PATHS = ("/api/insights", "/api/resumable-sessions?working_directory=%2Fwork")


class _CountedTerminal(fake_terminal.FakeTerminal):
    """Count each new read of the window list. The last read shows one window, which can be closed now."""

    def __init__(self, owner: str, *, open_now: bool) -> None:
        self.last_read = (fake_terminal.window(WINDOW, tags={values.SESSION_WINDOW_TAG: owner}),)
        super().__init__(self.last_read if open_now else ())
        self.new_reads = 0

    def windows(self) -> tuple[values.WindowInfo, ...]:
        self.new_reads += 1
        return super().windows()

    def last_windows(self) -> tuple[values.WindowInfo, ...]:
        return self.last_read


def _application() -> ProviderGraph:
    application = runtime.application()
    application.sessions.save(
        CODEX_HARNESS,
        Session(
            runtime.SESSION_ID,
            runtime.ACTOR_ID,
            runtime.FIXTURE_SOURCE,
            runtime.WORKING_DIRECTORY,
            terminal_window_id=WindowId(WINDOW),
        ),
    )
    return application


def _answers(owner: str, *, open_now: bool) -> tuple[tuple[HttpGetResponse, ...], int]:
    terminal = _CountedTerminal(owner, open_now=open_now)
    application = _application()
    override = (provider_terminal.terminal, TerminalAdapter(terminal.plugin(), application.sessions))
    with http_test_assets.running_server(application, override) as server:
        terminal.new_reads = 0
        answers = tuple(http_test_controls.get(server, path) for path in PATHS)
    return answers, terminal.new_reads


def _reads(owner: str, *, open_now: bool = True) -> tuple[int, int, bool, int]:
    (insights, resumable), new_reads = _answers(owner, open_now=open_now)
    assert (insights.status, resumable.status) == (http.HTTPStatus.OK, http.HTTPStatus.OK)
    return (
        insights.body.json["all_time"]["session_count"],
        insights.body.json["all_time"]["active_session_count"],
        resumable.body.json[0]["active"],
        new_reads,
    )


def test_owned_window_makes_session_active() -> None:
    """The window that the session owns makes it active; each of the two reads asks the terminal once."""
    assert _reads(runtime.SESSION_ID_TEXT) == (1, 1, True, 2)


def test_window_of_other_session_is_not_active() -> None:
    """The stored window shows on screen, but its owner tag names another session."""
    assert _reads(OTHER_SESSION) == (1, 0, False, 2)


def test_window_closed_now_is_not_active() -> None:
    """The last read of the engine still shows the window, but the window is closed now."""
    assert _reads(runtime.SESSION_ID_TEXT, open_now=False) == (1, 0, False, 2)


def test_disabled_harness_cannot_start_work_or_appear_in_queries() -> None:
    """Apply a change from another device and keep the stored session for later use."""
    application = _application()
    path = "/api/application/harness-visibility"
    with http_test_assets.running_server(application, None) as server:
        saved = http_test_controls.post(server, path, {"harness": CODEX_HARNESS, "enabled": False})
        assert saved.status == http.HTTPStatus.OK
        assert http_test_controls.get(server, PATHS[0]).body.json["all_time"]["session_count"] == 0
        assert http_test_controls.get(server, PATHS[1]).body.json == []
        refused = http_test_controls.post(
            server, "/api/sessions", {"harness": CODEX_HARNESS, "working_directory": "/work"},
        )
        assert refused.status == http.HTTPStatus.CONFLICT
        assert refused.body.json["reason"] == "harness is disabled"
        rename = http_test_controls.post(
            server, f"/api/sessions/{runtime.SESSION_ID}/controls/auto-name-session", {"request_id": "disabled"},
        )
        assert rename.status == http.HTTPStatus.CONFLICT
        assert rename.body.json["reason"] == "harness is disabled"
        assert http_test_controls.get(server, f"/api/harnesses/{CODEX_HARNESS}/catalog").status != http.HTTPStatus.OK
        http_test_controls.post(server, path, {"harness": CODEX_HARNESS, "enabled": True})
        assert http_test_controls.get(server, PATHS[1]).body.json[0]["session_id"] == runtime.SESSION_ID
