# Copyright (c) 2026 Zhambyl Yermagambet
"""A commit names what it changed, and wakes only the readers of that data.

Each commit woke every open stream, and each stream read its session in a full
read transaction, also when its session did not change. With ten panes open,
these reads used about a third of the daemon's busy time.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import Mock

from core.change_signal import EVERY_SESSION, STORE_CHANGE, Change, ChangeSignal, session_changes
from domain.ids import SessionId
from repository.contract.session_data import SessionDataChanges
from repository.impl.sqlite import connection, databases, session_data
from tests import sqlite_test_migrations

if TYPE_CHECKING:
    from pathlib import Path

SESSION = sqlite_test_migrations.SESSION
OTHER_SESSION = SessionId("session-two")
THIRD_SESSION = SessionId("session-three")
FIRST_CURSOR = 10


def _commit_other_data(database: connection.SqliteDatabase) -> None:
    with database.write() as write_connection:
        write_connection.execute("UPDATE schema_version SET applied_at=1 WHERE id=1")


async def _check_session_reader() -> None:
    signal = ChangeSignal()
    with signal.subscribe(session_changes(SESSION)) as changed:
        signal.publish(Change(frozenset((OTHER_SESSION,))))
        signal.publish(STORE_CHANGE)
        await asyncio.sleep(0)
        assert not changed.is_set()
        signal.publish(Change(frozenset((SESSION,))))
        await asyncio.wait_for(changed.wait(), 1)
        changed.clear()
        signal.publish(EVERY_SESSION)
        await asyncio.wait_for(changed.wait(), 1)


def test_reader_wakes_only_for_its_session() -> None:
    """A reader of one session sleeps through other sessions and other data, and wakes for a view switch."""
    asyncio.run(_check_session_reader())


def test_batch_names_each_changed_session() -> None:
    """One notice after a batch wakes the reader of each session that the batch changed."""
    signal = ChangeSignal()
    with (
        signal.subscribe_thread(session_changes(OTHER_SESSION)) as other,
        signal.subscribe_thread(session_changes(THIRD_SESSION)) as third,
        signal.subscribe_thread() as every,
    ):
        with signal.batch():
            signal.publish(Change(frozenset((SESSION,))))
            signal.publish(Change(frozenset((OTHER_SESSION,))))
            assert not other.is_set()
        assert other.is_set()
        assert every.is_set()
        assert not third.is_set()


def test_commit_names_what_it_changed(tmp_path: Path) -> None:
    """A session write names its session, a write of other data names none, and a clear names every session."""
    database = databases.main_database(str(tmp_path / "main.db"))
    changes = Mock(spec=ChangeSignal)
    database.changes = changes
    store = session_data.SqliteSessionDataRepository(database)
    entry = replace(sqlite_test_migrations.an_entry("entry-one"), session_id=OTHER_SESSION)

    store.apply(OTHER_SESSION, SessionDataChanges(entries=(entry,)), FIRST_CURSOR)
    _commit_other_data(database)
    store.clear()

    published = [notice.args[0] for notice in changes.publish.call_args_list]
    assert published == [Change(frozenset((OTHER_SESSION,))), STORE_CHANGE, EVERY_SESSION]
