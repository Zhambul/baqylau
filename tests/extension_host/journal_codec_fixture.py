# Copyright (c) 2026 Zhambyl Yermagambet
"""Read where a stored journal keeps its steps and bodies, and make the codec 2 form of an older daemon."""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import sqlite3

    from tests.extension_host.interpretation_fixture import InterpretationCase

NORMALIZED_CODEC_VERSION = 2
INLINE_CODEC_VERSION = 3
_TABLE_STAGES_SQL = "SELECT stage FROM interpretation_journal_steps ORDER BY step_index"
_ROW_STAGES_SQL = (
    "SELECT json_extract(step.value, '$.stage') FROM interpretation_journals AS journal, "
    "json_each(journal.proposal, '$.stored_steps') AS step ORDER BY CAST(step.key AS INTEGER)"
)
# The kind of each body that a journal keeps: in the shared table (codec 2) or in its row (codec 3).
KEPT_KINDS_SQL = (
    "SELECT kind FROM interpretation_bodies UNION ALL "
    "SELECT json_extract(body.value, '$.kind') FROM interpretation_journals AS journal, "
    "json_each(journal.proposal, '$.bodies') AS body ORDER BY 1"
)
# The form of an older daemon: each step in the step table, and each body in the shared table with a link.
_OLDER_FORM_SQL = (
    (
        "INSERT INTO interpretation_journal_steps(history_revision, raw_event_id, step_index, stage, step) "
        "SELECT journal.history_revision, journal.raw_event_id, CAST(step.key AS INTEGER), "
        "json_extract(step.value, '$.stage'), step.value FROM interpretation_journals AS journal, "
        "json_each(journal.proposal, '$.stored_steps') AS step"
    ),
    (
        "INSERT OR IGNORE INTO interpretation_bodies(digest, kind, byte_length, body, created_at) "
        "SELECT json_extract(body.value, '$.digest'), json_extract(body.value, '$.kind'), "
        "json_extract(body.value, '$.byte_length'), json_extract(body.value, '$.body'), 0 "
        "FROM interpretation_journals AS journal, json_each(journal.proposal, '$.bodies') AS body"
    ),
    (
        "INSERT INTO interpretation_journal_bodies(history_revision, raw_event_id, digest) "
        "SELECT journal.history_revision, journal.raw_event_id, json_extract(body.value, '$.digest') "
        "FROM interpretation_journals AS journal, json_each(journal.proposal, '$.bodies') AS body"
    ),
    (
        "UPDATE interpretation_journals SET codec_version=2, "
        "proposal=json_set(json_remove(proposal, '$.stored_steps', '$.bodies'), '$.codec_version', 2)"
    ),
)


class StoredSteps(NamedTuple):
    """Tell where the one journal of a store keeps its steps."""

    codec: int
    view_count: int
    table_stages: tuple[str, ...]
    row_stages: tuple[str, ...]


def stored_steps(case: InterpretationCase) -> StoredSteps:
    """Read the journal codec, the old-view row count, and the step stages of the table and of the row.

    Returns:
        Where the journal keeps its steps.

    """
    with case.store.database.read() as connection:
        codec = connection.execute("SELECT codec_version FROM interpretation_journals").fetchone()[0]
        view_count = len(connection.execute("SELECT * FROM interpretation_steps").fetchall())
        return StoredSteps(
            int(codec), view_count, _column(connection, _TABLE_STAGES_SQL), _column(connection, _ROW_STAGES_SQL),
        )


def store_as_normalized_rows(case: InterpretationCase) -> None:
    """Change the one journal to the codec 2 form of an older daemon.

    The header stays in the journal row. Each step goes to the step table,
    and each body to the shared body table with a link.
    """
    with case.store.database.write() as connection:
        for statement in _OLDER_FORM_SQL:
            connection.execute(statement)


def _column(connection: sqlite3.Connection, sql: str) -> tuple[str, ...]:
    rows = connection.execute(sql).fetchall()
    return tuple(str(row[0]) for row in rows)
