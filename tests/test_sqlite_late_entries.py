# Copyright (c) 2026 Zhambyl Yermagambet
"""A reader that follows entry rows gets an entry committed later at an old canonical cursor (P08-T03)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import session_entry_rows
from tests import (
    sqlite_domain_dependencies as domain_dependencies,
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
    sqlite_test_migrations,
)

if TYPE_CHECKING:
    import pytest

SESSION = domain_dependencies.domain_ids.SessionId("session-one")
FACT_CURSOR = 20
PAGE_LIMIT = 10
FIRST = "first"
LATE = "late"
# Three writes after the first commit, one commit each.
LATE_WRITES = ("late-0", "late-1", "late-2")
LAST_CURSOR = FACT_CURSOR + len(LATE_WRITES)


def commit(store: test_dependencies.SqliteSessionDataRepository, entry_id: str, cursor: int = FACT_CURSOR) -> None:
    """Commit one entry at the fact's canonical cursor, as the core consumer and a projection both do."""
    changes = repository_dependencies.SessionDataChanges(entries=(sqlite_test_migrations.an_entry(entry_id),))
    store.apply(SESSION, changes, cursor)


def test_late_entry_follows_the_entry_rows(main: repository_dependencies.SqliteDatabase) -> None:
    """After the core entry, a projection's entry at the same canonical cursor comes by its new row."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    commit(store, "core")
    first = store.delta(SESSION, FACT_CURSOR - 1)
    commit(store, "card")

    late = store.delta(SESSION, first.cursor, first.entry_cursor)

    assert [entry.entry_id for entry in first.entries] == ["core"]
    assert [entry.entry_id for entry in late.entries] == ["card"]
    assert store.delta(SESSION, late.cursor, late.entry_cursor).empty


def test_reader_has_the_rows_of_its_cursor(main: repository_dependencies.SqliteDatabase) -> None:
    """A reader that names only its canonical cursor has every row at or before it."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    commit(store, "core")
    commit(store, "card")

    delta = store.delta(SESSION, FACT_CURSOR)

    assert delta.empty
    stored = store.entries_page(SESSION, limit=PAGE_LIMIT).entries
    assert delta.entry_cursor == max(entry.cursor for entry in stored)


def test_late_entry_keeps_the_reader_cursor(main: repository_dependencies.SqliteDatabase) -> None:
    """A late entry at an old canonical cursor does not move the reader back.

    A reader that moved back would get every later entry again.
    """
    store = test_dependencies.SqliteSessionDataRepository(main)
    commit(store, FIRST)
    changes = repository_dependencies.SessionDataChanges(entries=(sqlite_test_migrations.an_entry("later"),))
    store.apply(SESSION, changes, FACT_CURSOR + 2)
    first = store.delta(SESSION, FACT_CURSOR - 1)
    commit(store, LATE)

    late = store.delta(SESSION, first.cursor, first.entry_cursor)

    assert [entry.entry_id for entry in late.entries] == [LATE]
    assert late.cursor == first.cursor == FACT_CURSOR + 2
    assert store.delta(SESSION, late.cursor, late.entry_cursor).empty


def test_late_entries_come_in_pages(
    main: repository_dependencies.SqliteDatabase, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reader with an old entry row gets the late entries in pages of whole writes, each one once.

    Before, every late entry went in one read with no content budget.
    """
    store = test_dependencies.SqliteSessionDataRepository(main)
    for offset, entry_id in enumerate((FIRST, *LATE_WRITES)):
        commit(store, entry_id, FACT_CURSOR + offset)
    old_row = store.delta(SESSION, FACT_CURSOR - 1).entries[0].cursor
    monkeypatch.setattr(session_entry_rows, "PAGE_CONTENT_BYTES", 1)

    # The reader is at the last commit, but it names the row of the first commit.
    reads = read_on(store, old_row)

    assert reads == [
        ((LATE_WRITES[0],), LAST_CURSOR, False),
        ((LATE_WRITES[1],), LAST_CURSOR, False),
        ((LATE_WRITES[2],), LAST_CURSOR, True),
    ]


def read_on(store: test_dependencies.SqliteSessionDataRepository, entry_row: int) -> list[tuple[object, ...]]:
    """Read from the last commit and the entry row until a read is complete, as the session stream does.

    Returns:
        The entry ids, the canonical cursor, and the completeness of each read.

    """
    reads = [store.delta(SESSION, LAST_CURSOR, entry_row)]
    while not reads[-1].complete:
        last = reads[-1]
        reads.append(store.delta(SESSION, last.cursor, last.entry_cursor))
    summary: list[tuple[object, ...]] = []
    for read in reads:
        entry_ids = tuple(entry.entry_id for entry in read.entries)
        summary.append((entry_ids, read.cursor, read.complete))
    return summary
