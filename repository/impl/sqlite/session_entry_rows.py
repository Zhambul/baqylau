# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a session's entry rows after both a canonical cursor and an entry row.

An entry keeps the canonical cursor of the fact that made it. A projection
commits its entries after the core entries of the same fact, so a reader that
already has that canonical cursor finds them only by their new rows.

A read gets each row one time, with its size, and stops at its content budget.
It does not read the sizes first and then the same rows again.
"""

from __future__ import annotations

import itertools
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from operator import itemgetter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.ids import ActorId, SessionId

ROW = "cursor"
COMMIT = "commit_cursor"
# The sort key of rows in feed order.
FEED_ORDER = itemgetter(COMMIT, ROW)
CONTENT_BYTES = "content_bytes"
# The content of one read. A command can write many megabytes, and a reader that
# returns after a long time must not get all of them in one frame.
PAGE_CONTENT_BYTES = 1_048_576
# A late entry is at or before the reader's canonical cursor, after the reader's
# entry row. Only its row finds it again, so a read of late entries goes in row order.
_LATE_ROWS_SQL = (
    "SELECT *, length(CAST(payload AS BLOB)) AS content_bytes FROM session_entries "
    "WHERE session_id=? AND commit_cursor <= ? AND cursor > ? ORDER BY cursor"
)
_COMMIT_ROWS_SQL = (
    "SELECT *, length(CAST(payload AS BLOB)) AS content_bytes FROM session_entries "
    "WHERE session_id=? AND commit_cursor > ? ORDER BY commit_cursor, cursor"
)


@dataclass(frozen=True)
class EntryRowRead:
    """Keep the entries and the row through which the reader checked for late writes."""

    rows: list[sqlite3.Row]
    entry_cursor: int
    # The canonical cursor of a read that stopped at its content budget. The
    # reader then has every entry at or before it, except the late entries
    # after its new highest row.
    page_end: int | None = None

    @classmethod
    def of(cls, rows: list[sqlite3.Row], known: int, page_end: int | None) -> EntryRowRead:
        """Advance the check for late writes past the rows of this page.

        Returns:
            The read.

        """
        delivered = (int(found[ROW]) for found in rows)
        return cls(rows, max((known, *delivered)), page_end)


@dataclass(frozen=True)
class ReadStep:
    """Keep one part that a read holds whole: the late entries of one write, or one complete commit."""

    late: bool
    # The canonical cursor of the write or of the commit.
    commit_cursor: int
    # The rows come from the database only as the read asks for them.
    rows: Iterator[sqlite3.Row]


@dataclass
class _Page:
    """Collect the rows of the complete steps that the content budget holds."""

    late: list[sqlite3.Row] = field(default_factory=list)
    commits: list[sqlite3.Row] = field(default_factory=list)
    content_bytes: int = 0
    last: ReadStep | None = None

    def hold(self, read_step: ReadStep) -> bool:
        """Add all the rows of one step, or none of them.

        The first step goes in the read, also when it is larger than the budget.
        A later step that goes past the budget stops the read at its first row
        past the budget, so the read does not get the rest of that step.

        Returns:
            False when the step goes past the budget and the read stops before it.

        """
        step_rows: list[sqlite3.Row] = []
        for found in read_step.rows:
            self.content_bytes += int(found[CONTENT_BYTES])
            if self.last is not None and self.content_bytes > PAGE_CONTENT_BYTES:
                return False
            step_rows.append(found)
        (self.late if read_step.late else self.commits).extend(step_rows)
        self.last = read_step
        return True

    def rows(self) -> list[sqlite3.Row]:
        """Put the late entries in feed order before the commits.

        Returns:
            The rows in feed order.

        """
        return sorted(self.late, key=FEED_ORDER) + self.commits

    def end(self, cursor: int) -> int:
        """Find the canonical cursor of a read that stopped.

        A read that stops in the late entries holds no commit, and its canonical cursor stays.

        Returns:
            The canonical cursor of the last complete commit, or the reader's cursor.

        """
        if self.last is None or self.last.late:
            return cursor
        return self.last.commit_cursor


def read_after(
    connection: sqlite3.Connection, session_id: SessionId, cursor: int, entry_cursor: int | None,
) -> EntryRowRead:
    """Read the entries after the canonical cursor or after the entry row, in feed order.

    Without an entry row, the reader has every row at or before its canonical cursor.
    A read holds the late entries first, then the commits after the cursor. When its
    content is more than the budget, it stops after the late entries of one write or
    after a complete commit.

    Returns:
        The rows, the next position for late writes, and where a stopped read ends.

    """
    known = known_row(connection, session_id, cursor) if entry_cursor is None else entry_cursor
    page = _Page()
    for read_step in read_steps(connection, str(session_id), cursor, known):
        if not page.hold(read_step):
            if not read_step.late:
                # The late read checked every row in this transaction. Each
                # remaining commit comes by commit_cursor. Only a new write
                # can add a late row, so do not scan the backlog on each page.
                newest = connection.execute(
                    "SELECT MAX(cursor) AS cursor FROM session_entries WHERE session_id=?", (session_id,),
                ).fetchone()
                known = max(known, int(newest[ROW]))
            return EntryRowRead.of(page.rows(), known, page.end(cursor))
    return EntryRowRead.of(page.rows(), known, None)


def read_steps(connection: sqlite3.Connection, session: str, cursor: int, known: int) -> Iterator[ReadStep]:
    """Give the late entries in row order, then the commits after the cursor in commit order.

    The steps come from the database only as the caller asks for them, so a read
    that stops early does not read the later entries.

    Yields:
        The steps of the read.

    """
    # The late entries of one write have rows that follow one another.
    yield from _steps(connection.execute(_LATE_ROWS_SQL, (session, cursor, known)), late=True)
    yield from _steps(connection.execute(_COMMIT_ROWS_SQL, (session, cursor)), late=False)


def _steps(found: Iterator[sqlite3.Row], *, late: bool) -> Iterator[ReadStep]:
    for commit_cursor, step_rows in itertools.groupby(found, key=itemgetter(COMMIT)):
        yield ReadStep(late=late, commit_cursor=int(commit_cursor), rows=step_rows)


def known_row(connection: sqlite3.Connection, session_id: SessionId, cursor: int) -> int:
    """Read the highest entry row at or before a canonical cursor, which a reader at that cursor has.

    Returns:
        The row, or zero.

    """
    found = connection.execute(
        # Start at the newest row. A range on commit_cursor can read the entire session.
        "SELECT MAX(cursor) AS cursor FROM session_entries INDEXED BY index_session_entries_session "
        "WHERE session_id=? AND commit_cursor <= ?",
        (str(session_id), cursor),
    ).fetchone()
    highest = None if found is None else found[ROW]
    return 0 if highest is None else int(highest)


@dataclass(frozen=True)
class PageBounds:
    """Set the first fact or the last row of the previous page as the upper bound."""

    at: int | None
    before: int | None
    limit: int

    def rows(
        self, connection: sqlite3.Connection, session_id: SessionId, actor_id: ActorId | None,
    ) -> list[sqlite3.Row]:
        """Read one extra row to detect an older page.

        Returns:
            The rows in reverse feed order.

        """
        select = "SELECT * FROM session_entries"
        bounds = "WHERE session_id=?"
        args: tuple[str | int, ...] = (session_id,)
        if self.at is not None:
            bounds += " AND commit_cursor <= ?"
            args += (self.at,)
        if self.before is not None:
            bounds += (
                " AND (commit_cursor, cursor) < "
                "(SELECT commit_cursor, cursor FROM session_entries WHERE cursor=?)"
            )
            args += (self.before,)
        if actor_id is None:
            query = f"{select} {bounds}"
        else:
            # Show the assignments that this actor gave to its children. SQLite
            # merges two ordered index reads and stops at the limit.
            query = (
                f"{select} INDEXED BY index_session_entries_actor {bounds} AND actor_id=? UNION ALL "
                f"{select} INDEXED BY index_session_entries_assignments {bounds} AND parent_actor_id=? AND actor_id!=? "
                "AND entry_type IN ('assignment_started', 'assignment_finished')"
            )
            args = (*args, actor_id, *args, actor_id, actor_id)
        return connection.execute(
            query + " ORDER BY commit_cursor DESC, cursor DESC LIMIT ?",
            (*args, self.limit + 1),
        ).fetchall()
