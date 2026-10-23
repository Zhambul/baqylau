# Copyright (c) 2026 Zhambyl Yermagambet
"""Insights and the resume picker take the sessions on screen from the last terminal read.

A new terminal read for each stored session made the insights page wait about
one second in a store of 200 sessions, and longer when the terminal was busy.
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
    """Show one window, and count each new read of the window list."""

    def __init__(self, owner: str) -> None:
        shown = fake_terminal.window(WINDOW, tags={values.SESSION_WINDOW_TAG: owner})
        super().__init__((shown,))
        self.new_reads = 0

    def windows(self) -> tuple[values.WindowInfo, ...]:
        self.new_reads += 1
        return super().windows()

    def last_windows(self) -> tuple[values.WindowInfo, ...]:
        return tuple(self.windows_on_screen)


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


def _answers(owner: str) -> tuple[tuple[HttpGetResponse, ...], int]:
    terminal = _CountedTerminal(owner)
    application = _application()
    override = (provider_terminal.terminal, TerminalAdapter(terminal.plugin(), application.sessions))
    with http_test_assets.running_server(application, override) as server:
        terminal.new_reads = 0
        answers = tuple(http_test_controls.get(server, path) for path in PATHS)
    return answers, terminal.new_reads


def _reads(owner: str) -> tuple[int, int, bool, int]:
    (insights, resumable), new_reads = _answers(owner)
    assert (insights.status, resumable.status) == (http.HTTPStatus.OK, http.HTTPStatus.OK)
    return (
        insights.body.json["all_time"]["session_count"],
        insights.body.json["all_time"]["active_session_count"],
        resumable.body.json[0]["active"],
        new_reads,
    )


def test_owned_window_makes_session_active() -> None:
    """The window that the session owns makes it active; the reads ask the terminal nothing."""
    assert _reads(runtime.SESSION_ID_TEXT) == (1, 1, True, 0)


def test_window_of_other_session_is_not_active() -> None:
    """The stored window shows on screen, but its owner tag names another session."""
    assert _reads(OTHER_SESSION) == (1, 0, False, 0)
