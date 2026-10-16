# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the bodies of one journal: as the proposal has them, rebuilt, or stored as before."""

from __future__ import annotations

from typing import TYPE_CHECKING

from extensions.models import interpretation_normalization as normalization
from repository.impl.sqlite.journal_derived_bodies import derived_bodies

if TYPE_CHECKING:
    from domain.ids import RawEventId
    from extensions.models.interpretation_bodies import StoredBody
    from extensions.models.interpretations import InterpretationCommit
    from tests.extension_host.interpretation_fixture import InterpretationCase

HISTORY = "default"
_OLD_BODY_SQL = (
    "INSERT OR IGNORE INTO interpretation_bodies(digest, kind, byte_length, body, created_at) VALUES(?, ?, ?, ?, 0)"
)
_OLD_LINK_SQL = (
    "INSERT INTO interpretation_journal_bodies(history_revision, raw_event_id, digest) VALUES('default', ?, ?)"
)

type Bodies = dict[str, tuple[str, bytes]]


def proposal_bodies(request: InterpretationCommit) -> Bodies:
    """Encode every body of one proposal as the journal writer encodes it.

    Returns:
        Each body kind and bytes by digest.

    """
    return _by_digest(_bodies(request))


def rebuilt_bodies(case: InterpretationCase, raw_event_id: RawEventId) -> Bodies:
    """Make again the bodies that other tables keep for one journal.

    Returns:
        Each body kind and bytes by digest.

    """
    with case.store.database.read() as connection:
        return _by_digest(derived_bodies(connection, HISTORY, raw_event_id).bodies())


def store_every_body(case: InterpretationCase, request: InterpretationCommit) -> None:
    """Write every body of one journal, as the journals from before this change did."""
    raw_event_id = request.proposal.binding.raw_event_id
    with case.store.database.write() as connection:
        for body in _bodies(request):
            connection.execute(_OLD_BODY_SQL, _body_row(body))
            connection.execute(_OLD_LINK_SQL, (raw_event_id, body.ref.digest))


def _bodies(request: InterpretationCommit) -> tuple[StoredBody, ...]:
    _journal, store = normalization.normalize_proposal(request.proposal)
    return store.bodies()


def _body_row(body: StoredBody) -> tuple[str, str, int, str]:
    ref = body.ref
    return ref.digest, ref.kind, ref.byte_length, body.encoded.decode("utf-8")


def _by_digest(bodies: tuple[StoredBody, ...]) -> Bodies:
    return {body.ref.digest: _kind_and_bytes(body) for body in bodies}


def _kind_and_bytes(body: StoredBody) -> tuple[str, bytes]:
    return body.ref.kind, body.encoded
