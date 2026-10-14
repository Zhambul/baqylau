# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a session's entry rows after both a canonical cursor and an entry row.

An entry keeps the canonical cursor of the fact that made it. A projection
commits its entries after the core entries of the same fact, so a reader that
already has that canonical cursor finds them only by their new rows.
"""

from __future__ import annotations

import itertools
import sqlite3
from dataclasses import dataclass
from operator import itemgetter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from domain.ids import SessionId

ROW = "cursor"
COMMIT = "commit_cursor"
CONTENT_BYTES = "content_bytes"
# The content of one read. A command can write many megabytes, and a reader that
# returns after a long time must not get all of them in one frame.
PAGE_CONTENT_BYTES = 1_048_576
# The largest SQLite integer: the bound of a read that did not stop.
_NO_END = 9_223_372_036_854_775_807
# A late entry is at or before the reader's canonical cursor, after the reader's
# entry row. Only its row finds it again, so a read of late entries goes in row order.
_LATE_SIZES_SQL = (
    "SELECT cursor, commit_cursor, length(CAST(payload AS BLOB)) AS content_bytes FROM session_entries "
    "WHERE session_id=? AND commit_cursor <= ? AND cursor > ? ORDER BY cursor"
)
_LATE_ROWS_SQL = (
    "SELECT * FROM session_entries WHERE session_id=? AND commit_cursor <= ? AND cursor > ? AND cursor <= ? "
    "ORDER BY cursor"
)
_COMMIT_SIZES_SQL = (
    "SELECT commit_cursor, length(CAST(payload AS BLOB)) AS content_bytes FROM session_entries "
    "WHERE session_id=? AND commit_cursor > ? ORDER BY commit_cursor, cursor"
)
_COMMIT_ROWS_SQL = (
    "SELECT * FROM session_entries WHERE session_id=? AND commit_cursor > ? AND commit_cursor <= ? "
    "ORDER BY commit_cursor, cursor"
)


@dataclass(frozen=True)
class EntryRowRead:
    """Keep the entry rows of one read and the highest entry row that the reader then has."""

    rows: list[sqlite3.Row]
    entry_cursor: int
    # The canonical cursor of a read that stopped at its content budget. The
    # reader then has every entry at or before it, except the late entries
    # after its new highest row.
    page_end: int | None = None

    @classmethod
    def of(cls, rows: list[sqlite3.Row], known: int, page_end: int | None) -> EntryRowRead:
        """Name the highest entry row that the reader has after these rows.

        Returns:
            The read.

        """
        delivered = (int(found[ROW]) for found in rows)
        return cls(rows, max((known, *delivered)), page_end)


@dataclass(frozen=True)
class ReadStep:
    """Keep one part that a read holds whole: the late entries of one write, or one complete commit."""

    late: bool
    # The last row of the late entries, or the canonical cursor of the commit.
    position: int
    content_bytes: int

    @classmethod
    def late_write(cls, sizes: Iterable[sqlite3.Row]) -> ReadStep:
        """Make the step of the late entries of one write.

        Returns:
            The step.

        """
        written = list(sizes)
        last_row = int(written[-1][ROW])
        return cls(late=True, position=last_row, content_bytes=cls.content_of(written))

    @classmethod
    def commit(cls, commit_cursor: int, sizes: Iterable[sqlite3.Row]) -> ReadStep:
        """Make the step of one complete commit.

        Returns:
            The step.

        """
        return cls(late=False, position=int(commit_cursor), content_bytes=cls.content_of(sizes))

    @classmethod
    def content_of(cls, sizes: Iterable[sqlite3.Row]) -> int:
        """Add the content sizes of entries.

        Returns:
            The bytes.

        """
        return sum(int(size[CONTENT_BYTES]) for size in sizes)


@dataclass(frozen=True)
class ReadBounds:
    """Keep where a read ends: its last late row, its last commit, and its canonical cursor when it stopped."""

    last_row: int = _NO_END
    last_commit: int = _NO_END
    page_end: int | None = None

    @classmethod
    def at(cls, read_step: ReadStep | None, cursor: int) -> ReadBounds:
        """Find the bounds of a read that ends after this step.

        A read that stops in the late entries holds no commit, and its canonical cursor stays.

        Returns:
            The bounds; no bounds when the read did not stop.

        """
        if read_step is None:
            return cls()
        if read_step.late:
            return cls(last_row=read_step.position, last_commit=cursor, page_end=cursor)
        return cls(last_commit=read_step.position, page_end=read_step.position)

    def rows(self, connection: sqlite3.Connection, session: str, cursor: int, known: int) -> list[sqlite3.Row]:
        """Read the late entries, then the commits, inside these bounds.

        Returns:
            The rows in feed order.

        """
        late = connection.execute(_LATE_ROWS_SQL, (session, cursor, known, self.last_row))
        commits = connection.execute(_COMMIT_ROWS_SQL, (session, cursor, self.last_commit))
        return sorted(late, key=itemgetter(COMMIT, ROW)) + commits.fetchall()


def read_after(
    connection: sqlite3.Connection, session_id: SessionId, cursor: int, entry_cursor: int | None,
) -> EntryRowRead:
    """Read the entries after the canonical cursor or after the entry row, in feed order.

    Without an entry row, the reader has every row at or before its canonical cursor.
    A read holds the late entries first, then the commits after the cursor. When its
    content is more than the budget, it stops after the late entries of one write or
    after a complete commit.

    Returns:
        The rows, the reader's new highest row, and where a stopped read ends.

    """
    known = known_row(connection, session_id, cursor) if entry_cursor is None else entry_cursor
    session = str(session_id)
    end = read_end(read_steps(connection, session, cursor, known))
    bounds = ReadBounds.at(end, cursor)
    return EntryRowRead.of(bounds.rows(connection, session, cursor, known), known, bounds.page_end)


def read_steps(connection: sqlite3.Connection, session: str, cursor: int, known: int) -> Iterator[ReadStep]:
    """Give the late entries in row order, then the commits after the cursor in commit order.

    The steps come from the database only as the caller asks for them, so a read
    that stops early does not read the size of each later entry.

    Yields:
        The steps of the read.

    """
    late_sizes = connection.execute(_LATE_SIZES_SQL, (session, cursor, known))
    # The late entries of one write have rows that follow one another.
    for _, write in itertools.groupby(late_sizes, key=itemgetter(COMMIT)):
        yield ReadStep.late_write(write)
    commit_sizes = connection.execute(_COMMIT_SIZES_SQL, (session, cursor))
    for commit_cursor, sizes in itertools.groupby(commit_sizes, key=itemgetter(COMMIT)):
        yield ReadStep.commit(commit_cursor, sizes)


def read_end(steps: Iterable[ReadStep]) -> ReadStep | None:
    """Find the last step that the content budget holds.

    The first step goes in the read, also when it is larger than the budget.

    Returns:
        The last step of a stopped read, or None when every step is in the read.

    """
    content_bytes = 0
    end = None
    for step in steps:
        content_bytes += step.content_bytes
        if end is not None and content_bytes > PAGE_CONTENT_BYTES:
            return end
        end = step
    return None


def known_row(connection: sqlite3.Connection, session_id: SessionId, cursor: int) -> int:
    """Read the highest entry row at or before a canonical cursor, which a reader at that cursor has.

    Returns:
        The row, or zero.

    """
    found = connection.execute(
        "SELECT MAX(cursor) AS cursor FROM session_entries WHERE session_id=? AND commit_cursor <= ?",
        (str(session_id), cursor),
    ).fetchone()
    highest = None if found is None else found[ROW]
    return 0 if highest is None else int(highest)
