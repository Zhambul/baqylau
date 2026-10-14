# Copyright (c) 2026 Zhambyl Yermagambet
"""Tell a busy raw event store from a write that can never occur."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

import pytest

from repository.errors import StoreBusyError
from repository.impl.sqlite.connection import SqlitePragmas
from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.raw_events import SqliteRawEventRepository
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from pathlib import Path

SHORT_WAIT_SECONDS = 0.01
SHORT_WAIT_MILLISECONDS = 10


def test_locked_store_reports_busy(tmp_path: Path) -> None:
    """A write that waited too long for another writer can occur later, so the store says so.

    The hook recorder tries such a write again until it occurs, because the
    hook already has its reply.
    """
    path = str(tmp_path / "main.db")
    database = main_database(path)
    database.sqlite_pragmas = SqlitePragmas(
        busy_timeout_milliseconds=SHORT_WAIT_MILLISECONDS,
        timeout_seconds=SHORT_WAIT_SECONDS,
    )
    database.initialize()
    other_writer = sqlite3.connect(path, isolation_level=None)
    other_writer.execute("BEGIN IMMEDIATE")
    delivery = (raw_event({}, harness=CLAUDE_CODE_HARNESS, source_type="hook", raw_event_id="answered"),)

    with pytest.raises(StoreBusyError):
        SqliteRawEventRepository(database).record(delivery)
    other_writer.rollback()
    other_writer.close()
