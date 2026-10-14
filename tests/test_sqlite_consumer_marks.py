# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the pending scopes of a fact consumer from its mark, not from all scope heads.

Before, each engine pass read all scope heads and their cursors to find that
no scope was pending: about 650 pages on the live store, on each pass. The
mark says that no scope at or below it has a fact after the consumer's cursor.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models.scopes import InstallationScope

from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.schema import MAIN_SCHEMA_VERSION
from tests import consumer_mark_support as marks
from tests.transaction_steps import TransactionSteps

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from repository.impl.sqlite.connection import SqliteDatabase

FEW_SCOPES = 20
MANY_SCOPES = 2_000
# A seek costs about the same for each store size; a scan costs 100 times more.
MAXIMUM_GROWTH = 2
_UPGRADED_SQL = (
    "SELECT (SELECT COUNT(*) FROM extension_consumer_marks) AS marks, "
    "(SELECT version FROM schema_version WHERE id=1) AS version"
)


def test_idle_pass_does_not_grow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no new fact, a store with 100 times more scopes costs about the same, and takes no write lock."""
    few = TransactionSteps(marks.settled_store(str(tmp_path / "few.db"), FEW_SCOPES), monkeypatch)
    many = TransactionSteps(marks.settled_store(str(tmp_path / "many.db"), MANY_SCOPES), monkeypatch)

    assert few.count(marks.pending) == ()
    assert many.count(marks.pending) == ()
    assert many.steps / few.steps < MAXIMUM_GROWTH
    assert (few.writes, many.writes) == (0, 0)


def test_new_fact_reads_the_heads_after_the_mark(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A new fact in one scope costs about the same in a store with 100 times more scopes.

    Only the first pass after the fact moves the mark and takes the write lock.
    """
    few = TransactionSteps(marks.settled_store(str(tmp_path / "few.db"), FEW_SCOPES), monkeypatch)
    many = TransactionSteps(marks.settled_store(str(tmp_path / "many.db"), MANY_SCOPES), monkeypatch)
    first = marks.session(0)
    marks.add_head(few.database, first, FEW_SCOPES + 1)
    marks.add_head(many.database, first, MANY_SCOPES + 1)

    assert few.count(marks.pending) == (first,)
    assert many.count(marks.pending) == (first,)
    assert many.steps / few.steps < MAXIMUM_GROWTH
    # The scope stays pending until a pass advances it. Its newest facts can
    # all be refused, so later passes must stay reads: a write lock on each
    # pass makes hook and telemetry writes wait.
    assert many.count(marks.pending) == (first,)
    assert many.writes == 0


def test_scope_that_stays_behind_stays_pending(main: SqliteDatabase) -> None:
    """A scope that a failed pass did not advance stays pending while later scopes advance."""
    failing = marks.session(1)
    done = marks.session(2)
    later = marks.session(3)
    marks.add_head(main, failing, 1)
    marks.add_head(main, done, 2)
    assert marks.pending(main) == (failing, done)
    marks.advance(main, done, 2)
    assert marks.pending(main) == (failing,)

    marks.add_head(main, later, 3)

    assert marks.pending(main) == (failing, later)
    marks.advance(main, failing, 1)
    assert marks.pending(main) == (later,)


def test_limited_read_keeps_the_later_scopes(main: SqliteDatabase) -> None:
    """A read of one scope does not move the mark past the scopes that it did not return."""
    first, second = marks.session(1), marks.session(2)
    marks.add_head(main, first, 1)
    marks.add_head(main, second, 2)

    assert marks.pending(main, limit=1) == (first,)
    marks.advance(main, first, 1)
    assert marks.pending(main, limit=1) == (second,)


def test_other_scope_kinds_ignore_the_mark(main: SqliteDatabase) -> None:
    """A consumer that declares other scope kinds reads its scopes again, also those below the mark."""
    marks.add_head(main, InstallationScope(), 1)
    marks.add_head(main, marks.session(1), 2)
    marks.advance(main, marks.session(1), 2)
    assert marks.pending(main) == ()

    assert marks.pending(main, frozenset(("installation",))) == (InstallationScope(),)


def test_marks_after_upgrade(tmp_path: Path) -> None:
    """An upgraded store has the mark table and the head index."""
    upgraded = _upgraded(str(tmp_path / "main.db"))

    with upgraded.read() as connection:
        columns = [row["name"] for row in connection.execute("PRAGMA index_info(index_canonical_scope_heads_cursor)")]
        stored = connection.execute(_UPGRADED_SQL).fetchone()

    assert (columns, stored["marks"], stored["version"]) == (
        ["history_revision", "head_cursor"], 0, MAIN_SCHEMA_VERSION,
    )


def _upgraded(database_path: str) -> SqliteDatabase:
    old_database = main_database(database_path)
    old_database.initialize()
    with old_database.write() as connection:
        connection.execute("DROP TABLE extension_consumer_marks")
        connection.execute("DROP INDEX index_canonical_scope_heads_cursor")
        connection.execute("UPDATE schema_version SET version=version-1 WHERE id=1")
    upgraded = main_database(database_path)
    upgraded.initialize()
    return upgraded
