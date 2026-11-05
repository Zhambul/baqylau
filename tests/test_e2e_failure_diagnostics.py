# Copyright (c) 2026 Zhambyl Yermagambet
"""Tests for focused live E2E failure reports."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

import pytest

from tests.e2e import e2e_fixture_planning
from tests.e2e.testkit.failure_storage import stored_window_ids

if TYPE_CHECKING:
    from pathlib import Path


def test_stored_window_ids_include_only_windows(tmp_path: Path) -> None:
    """Verify stored window identifiers include only windows owned by the end-to-end database."""
    database = tmp_path / "main.db"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE sessions(terminal_window_id TEXT);
        CREATE TABLE raw_events(terminal_window_id TEXT);
        INSERT INTO sessions VALUES ('e2e-host'), (NULL);
        INSERT INTO raw_events VALUES ('e2e-host'), ('e2e-child'), (NULL);
        """,
    )
    connection.close()

    assert stored_window_ids(tmp_path) == frozenset(("e2e-host", "e2e-child"))


def test_a_launch_without_session_keeps_window(tmp_path: Path) -> None:
    """Verify that a report includes the window of a launch that started no session.

    In the Codex e2e failures of 2026-11-05, Codex opened, but its session
    never started, and each stall report showed no window.
    """
    connection = sqlite3.connect(tmp_path / "audit.db")
    connection.executescript(
        """
        CREATE TABLE state_files(path TEXT NOT NULL, action TEXT NOT NULL);
        INSERT INTO state_files VALUES ('e2e-terminal:1', 'launch-startup'), ('e2e-other', 'pane-open');
        """,
    )
    connection.close()

    assert stored_window_ids(tmp_path) == frozenset(("e2e-terminal:1",))


def test_pytest_finds_the_failure_report_wrapper() -> None:
    """Verify that pytest calls the E2E failure report for each test report."""
    plugin_manager = pytest.PytestPluginManager()
    plugin_manager.register(e2e_fixture_planning)

    wrappers = plugin_manager.hook.pytest_runtest_makereport.get_hookimpls()
    assert [hook.plugin for hook in wrappers if hook.wrapper] == [e2e_fixture_planning]
