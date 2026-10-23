# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep each journal read exact when the journal leaves out the bodies that other tables keep.

A journal does not store the raw input and the content of its original, or
the facts that it links. The read makes them again. These checks compare the
bodies made again with the bodies of the proposal, byte for byte.
"""

from pathlib import Path

import pytest

from domain.ids import RawEventId
from repository.impl.sqlite.raw_event_audits import SqliteRawEventAuditRepository
from tests import sqlite_test_fixtures as native, storage_reads
from tests.extension_host import (
    interpretation_fixture as fixtures,
    journal_body_fixture as bodies,
    journal_codec_fixture as codecs,
    journal_derived_fixture as journals,
)

SECOND_RAW_EVENT_ID = "raw-second"
SECOND_POSITION = "2"
OTHER_TURN = "turn-other"
CHANGED_PAYLOAD = b'{"changed": true}'


def test_core_journal_stores_no_kept_body(tmp_path: Path) -> None:
    """A core journal stores no raw input, content, or accepted fact, and reads back exactly."""
    case = fixtures.installed(tmp_path)
    request = journals.core_request(case, native.a_raw_event(), journals.started_fact(native.FIRST_RAW_EVENT_ID))

    case.store.record_interpretation(request)

    assert journals.column(case, journals.STORED_KINDS_SQL) == ()
    assert journals.column(case, journals.LINKS_SQL) == ()
    raw_event_id = request.proposal.binding.raw_event_id
    assert storage_reads.find_interpretation(case.store, journals.HISTORY, raw_event_id) == request


def test_rebuilt_bodies_equal_proposal_bodies(tmp_path: Path) -> None:
    """Each body made again has the same kind, digest, and bytes as the body of the proposal."""
    case = fixtures.installed(tmp_path)
    request = journals.core_request(case, native.a_raw_event(), journals.started_fact(native.FIRST_RAW_EVENT_ID))
    case.store.record_interpretation(request)

    rebuilt = bodies.rebuilt_bodies(case, request.proposal.binding.raw_event_id)

    assert rebuilt == bodies.proposal_bodies(request)


def test_old_journal_reads_the_same(tmp_path: Path) -> None:
    """A journal from before this change, with every body stored, still reads back exactly."""
    case = fixtures.installed(tmp_path)
    request = journals.core_request(case, native.a_raw_event(), journals.started_fact(native.FIRST_RAW_EVENT_ID))
    case.store.record_interpretation(request)
    codecs.store_as_normalized_rows(case)

    bodies.store_every_body(case, request)

    raw_event_id = request.proposal.binding.raw_event_id
    assert storage_reads.find_interpretation(case.store, journals.HISTORY, raw_event_id) == request


def test_changed_duplicate_keeps_its_body(tmp_path: Path) -> None:
    """A later fact with the same identity but another body keeps that body in its journal."""
    case = fixtures.installed(tmp_path)
    case.store.record_interpretation(
        journals.core_request(case, native.a_raw_event(), journals.started_fact(native.FIRST_RAW_EVENT_ID)),
    )
    second = native.a_raw_event(SECOND_RAW_EVENT_ID, SECOND_POSITION)
    later = journals.core_request(case, second, journals.started_fact(SECOND_RAW_EVENT_ID, OTHER_TURN))

    outcome = case.store.record_interpretation(later)

    assert len(outcome.deduplicated) == 1
    assert journals.column(case, journals.STORED_KINDS_SQL) == ("canonical_fact",)
    found = storage_reads.find_interpretation(case.store, journals.HISTORY, RawEventId(SECOND_RAW_EVENT_ID))
    assert found == later


def test_audit_reads_no_journal_body(tmp_path: Path) -> None:
    """The raw-event audit shows the steps even when a body cannot be made again.

    The audit reads the journal header and its steps, never a body, so a
    changed encoding of a kept body can stop only the exact commit retry.
    """
    case = fixtures.installed(tmp_path)
    request = journals.core_request(case, native.a_raw_event(), journals.started_fact(native.FIRST_RAW_EVENT_ID))
    case.store.record_interpretation(request)
    raw_event_id = request.proposal.binding.raw_event_id
    with case.store.database.write() as connection:
        connection.execute("UPDATE raw_events SET payload=? WHERE raw_event_id=?", (CHANGED_PAYLOAD, raw_event_id))

    audit = SqliteRawEventAuditRepository(case.store.database).audit(raw_event_id)

    assert audit is not None and audit.interpretation is not None
    assert len(audit.interpretation.steps) == len(request.proposal.steps)
    with pytest.raises(ValueError, match="no matching stored body"):
        storage_reads.find_interpretation(case.store, journals.HISTORY, raw_event_id)
