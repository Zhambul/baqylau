# Copyright (c) 2026 Zhambyl Yermagambet
"""A delta page holds each complete commit that its content budget holds, and never part of a commit.

A read gets each entry row one time with its size, and stops at the first row
past the budget. The rows of that commit come in the next page.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import session_entry_rows
from tests import (
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
    sqlite_test_migrations,
)

if TYPE_CHECKING:
    import pytest

    from repository.contract.session_data import SessionDelta

SESSION = sqlite_test_migrations.SESSION
FIRST_CURSOR = 20
COMMITS = (("a-1", "a-2"), ("b-1",), ("c-1", "c-2"))
# The rows of the two first commits and the first row of the last commit.
HELD_ROWS = 4
FIRST_PAGE = (*COMMITS[0], *COMMITS[1])


def _content_bytes(main: repository_dependencies.SqliteDatabase) -> int:
    with main.read() as connection:
        sizes = connection.execute(
            "SELECT length(CAST(payload AS BLOB)) AS size FROM session_entries ORDER BY cursor LIMIT ?", (HELD_ROWS,),
        ).fetchall()
    return sum(int(size["size"]) for size in sizes)


def _commit(store: test_dependencies.SqliteSessionDataRepository, offset: int, entry_ids: tuple[str, ...]) -> None:
    entries = tuple(sqlite_test_migrations.an_entry(entry_id) for entry_id in entry_ids)
    store.apply(SESSION, repository_dependencies.SessionDataChanges(entries=entries), FIRST_CURSOR + offset)


def _page(delta: SessionDelta) -> tuple[tuple[str, ...], bool]:
    return tuple(entry.entry_id for entry in delta.entries), delta.complete


def test_page_holds_whole_commits(
    main: repository_dependencies.SqliteDatabase, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Hold the two first commits, and stop before the commit that only part of fits in the budget."""
    store = test_dependencies.SqliteSessionDataRepository(main)
    for offset, entry_ids in enumerate(COMMITS):
        _commit(store, offset, entry_ids)
    monkeypatch.setattr(session_entry_rows, "PAGE_CONTENT_BYTES", _content_bytes(main))

    first = store.delta(SESSION, FIRST_CURSOR - 1)
    last = store.delta(SESSION, first.cursor, first.entry_cursor)

    assert _page(first) == (FIRST_PAGE, False)
    assert first.cursor == FIRST_CURSOR + 1
    assert _page(last) == (COMMITS[2], True)
