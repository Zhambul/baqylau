# Copyright (c) 2026 Zhambyl Yermagambet
"""Read and move one session's rows with the session index, not with a full table read.

A history switch moved a session with one OR of `session_id` and the scope's
session id. SQLite read the full raw and fact tables for each statement, inside
one write transaction. In a 7 GB database, the switch held the write lock for
4 minutes, and the hook writes of that time were lost.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from repository.impl.sqlite import history_checks, history_switch, session_history

if TYPE_CHECKING:
    from repository.impl.sqlite.connection import SqliteDatabase

SESSION = "session-one"
HISTORY = "default"
CANDIDATE = "candidate"
STATEMENTS = (
    (session_history._SESSION_RAW_SQL, (SESSION, SESSION, 0, CANDIDATE, 10)),  # noqa: SLF001 -- Check the stored SQL.
    (history_checks._UNREAD_INPUT_SQL, (SESSION, SESSION, 0, CANDIDATE)),  # noqa: SLF001 -- Check the stored SQL.
    (session_history._SESSION_FACTS_SQL, (HISTORY, SESSION, SESSION)),  # noqa: SLF001 -- Check the stored SQL.
    (history_checks._SESSION_HEAD_SQL, (HISTORY, SESSION, SESSION)),  # noqa: SLF001 -- Check the stored SQL.
    (history_checks._PENDING_SQL, (SESSION, SESSION)),  # noqa: SLF001 -- Check the stored SQL.
    (history_switch._MOVE_FACTS_SQL, (CANDIDATE, HISTORY, SESSION, SESSION)),  # noqa: SLF001 -- Check the stored SQL.
    (history_switch._HEADS_SQL, (SESSION, SESSION)),  # noqa: SLF001 -- Check the stored SQL.
    *(
        (statement, (CANDIDATE, HISTORY, SESSION, SESSION))
        for statement in history_switch._MOVE_INTERPRETATION_SQL  # noqa: SLF001 -- Check the stored SQL.
    ),
)


@pytest.mark.parametrize(("statement", "arguments"), STATEMENTS)
def test_session_rows_use_the_session_index(
    main: SqliteDatabase, statement: str, arguments: tuple[object, ...],
) -> None:
    """Each statement finds the session's rows by the session index, and reads no full table.

    A read of all rows of a history, or of all rows after a cursor, is also a
    full read in practice.
    """
    with main.read() as connection:
        plan = [row["detail"] for row in connection.execute(f"EXPLAIN QUERY PLAN {statement}", arguments)]
    assert any(step.endswith("(session_id=?)") for step in plan)
    assert all(not step.startswith(("SCAN raw_events", "SCAN canonical_events")) for step in plan)
