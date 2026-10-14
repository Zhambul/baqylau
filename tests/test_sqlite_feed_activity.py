# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the newest feed cursor and time of a session with index seeks, not a scan of its feed.

The engine reads one session aggregate for each folded fact, and a pane
reads one every 2 s. A read that scanned all feed rows of a large session
made each engine pass slow, and a slow disk then stopped the interpreter
for 15 minutes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.schema import MAIN_SCHEMA_VERSION
from repository.impl.sqlite.session_data import SqliteSessionDataRepository
from tests import canonical_sessiondata_api_values as api_values, sqlite_feed_support as feeds

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from domain.session_state import SessionData
    from repository.impl.sqlite.connection import SqliteDatabase

SMALL_FEED = 1_000
LARGE_FEED = 40_000
# A seek costs about the same for each feed size; a scan costs 40 times more.
MAXIMUM_GROWTH = 2
LATE_CURSOR = SMALL_FEED + 10
DATABASE_NAME = "main.db"


def test_session_reads_do_not_grow_with_the_feed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A feed 40 times larger costs about the same number of SQLite steps."""
    small = feeds.StepCounter(feeds.feed_store(tmp_path / "small.db", SMALL_FEED), monkeypatch)
    large = feeds.StepCounter(feeds.feed_store(tmp_path / "large.db", LARGE_FEED), monkeypatch)

    growth = [
        large.steps(read) / small.steps(read)
        for read in (_read_session, SqliteSessionDataRepository.running, SqliteSessionDataRepository.visible)
    ]

    assert max(growth) < MAXIMUM_GROWTH


def test_newest_cursor_and_time_stay_correct(tmp_path: Path) -> None:
    """The newest time is the largest known time, also when a later row has no time."""
    repository = feeds.feed_store(tmp_path / DATABASE_NAME, SMALL_FEED)
    feeds.add_entry(tmp_path / DATABASE_NAME, LATE_CURSOR, None)

    read = repository.read(api_values.SESSION)

    assert read is not None
    aggregates = (read, *repository.visible(), *repository.running())
    assert {_newest(aggregate) for aggregate in aggregates} == {(LATE_CURSOR, feeds.NEWEST_TIME)}


def test_activity_index_after_upgrade(tmp_path: Path) -> None:
    """An upgraded store has the index that serves the newest feed time."""
    upgraded = _upgraded(str(tmp_path / DATABASE_NAME))

    with upgraded.read() as connection:
        columns = [row["name"] for row in connection.execute("PRAGMA index_info(index_session_entries_activity)")]
        version = connection.execute("SELECT version FROM schema_version WHERE id=1").fetchone()["version"]

    assert (columns, version) == (["session_id", "occurred_at"], MAIN_SCHEMA_VERSION)


def _read_session(repository: SqliteSessionDataRepository) -> object:
    return repository.read(api_values.SESSION)


def _newest(aggregate: SessionData) -> tuple[int, float | None]:
    return aggregate.cursor, aggregate.last_activity_at


def _upgraded(database_path: str) -> SqliteDatabase:
    old_database = main_database(database_path)
    old_database.initialize()
    with old_database.write() as connection:
        connection.execute("DROP INDEX index_session_entries_activity")
        connection.execute("UPDATE schema_version SET version=version-1 WHERE id=1")
    upgraded = main_database(database_path)
    upgraded.initialize()
    return upgraded
