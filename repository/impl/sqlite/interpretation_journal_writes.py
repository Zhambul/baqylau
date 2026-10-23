# Copyright (c) 2026 Zhambyl Yermagambet
"""Write one normalized journal as one row: its header, its ordered steps, and its own bodies (codec 3).

A body that other tables keep is not written: the raw input and the content
of the journal's own original, and each fact that it links. The expansion
makes them again (`journal_derived_bodies`). So the facts
and their links must be written before the journal.
"""

import sqlite3

from extensions.models import interpretation_normalization as normalization
from extensions.models.interpretation_bodies import BodyStore, StoredBody
from extensions.models.interpretation_inline_journal import CODEC_VERSION, InlineJournal, inline_journal
from extensions.models.interpretations import MAX_INTERPRETATION_BYTES, InterpretationBinding, InterpretationCommit
from repository.impl.sqlite.journal_derived_bodies import derived_bodies

_VERDICT_SQL = (
    "INSERT INTO interpretations(raw_event_id, translator_version, decision, reason, completed_at, "
    "history_revision, runtime_revision) VALUES(?, ?, ?, ?, ?, ?, ?)"
)
_JOURNAL_SQL = (
    "INSERT INTO interpretation_journals(history_revision, raw_event_id, proposal, codec_version) "
    "VALUES(?, ?, ?, ?)"
)


def write_journal(connection: sqlite3.Connection, request: InterpretationCommit) -> None:
    """Write one complete normalized journal inside the current transaction.

    Raises:
        ValueError: If the normalized journal exceeds its size limit.

    """
    proposal = request.proposal
    binding = proposal.binding
    journal, store = normalization.normalize_proposal(proposal)
    if normalization.normalized_byte_length(journal, store) > MAX_INTERPRETATION_BYTES:
        message = "interpretation journal exceeds its normalized size limit"
        raise ValueError(message)
    _write_verdict(connection, request)
    _write_row(connection, binding, inline_journal(journal, _own_bodies(connection, binding, store)))
    if binding.mode == "live":
        connection.execute("DELETE FROM pending_raw_events WHERE raw_event_id=?", (binding.raw_event_id,))


def _write_verdict(connection: sqlite3.Connection, request: InterpretationCommit) -> None:
    proposal = request.proposal
    binding = proposal.binding
    connection.execute(
        _VERDICT_SQL,
        (binding.raw_event_id, proposal.translator_version, proposal.decision, proposal.reason, request.completed_at,
         binding.history_revision, binding.runtime_revision),
    )


def _write_row(connection: sqlite3.Connection, binding: InterpretationBinding, journal: InlineJournal) -> None:
    document = journal.model_dump_json()
    connection.execute(_JOURNAL_SQL, (binding.history_revision, binding.raw_event_id, document, CODEC_VERSION))


def _own_bodies(
    connection: sqlite3.Connection, binding: InterpretationBinding, store: BodyStore,
) -> tuple[StoredBody, ...]:
    """Select the bodies that only the journal keeps.

    Returns:
        The bodies of the journal that the derived bodies do not make again.

    """
    kept = derived_bodies(connection, binding.history_revision, binding.raw_event_id)
    derived = {body.ref.digest for body in kept.bodies()}
    return tuple(body for body in store.bodies() if body.ref.digest not in derived)
