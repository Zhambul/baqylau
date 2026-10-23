# Copyright (c) 2026 Zhambyl Yermagambet
"""Build core journals as the engine builds them."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

from domain import ids, records
from extensions.mapper.core_events import public_candidate
from extensions.models import interpretation_steps as steps, interpretations, processing_input
from repository.impl.sqlite import raw_events
from tests import sqlite_test_fixtures as native
from tests.extension_host import interpretation_fixture as fixtures, journal_codec_fixture as codecs

if TYPE_CHECKING:
    from baqylau_extension_api.models.canonical import CoreFact

    from harness.models.raw_events import RawEvent

HISTORY = "default"
TRANSLATOR = "core-v1"
STORED_KINDS_SQL = codecs.KEPT_KINDS_SQL
LINKS_SQL = "SELECT digest FROM interpretation_journal_bodies"


def started_fact(raw_event_id: str, turn_id: str | None = None) -> CoreFact:
    """Build the fixture session start that names one raw event.

    Returns:
        The core fact, with another turn when one is given.

    """
    started = replace(native.a_started_event(), raw_event_ids=(ids.RawEventId(raw_event_id),))
    if turn_id is not None:
        started = replace(started, turn_id=ids.TurnId(turn_id))
    return public_candidate(started)


def core_request(
    case: fixtures.InterpretationCase, raw: RawEvent, fact: CoreFact,
) -> interpretations.InterpretationCommit:
    """Store one raw event and build its core journal, as the engine builds it.

    Returns:
        A core proposal with a lifecycle step and an activity step.

    """
    raw_events.SqliteRawEventRepository(case.store.database).record((raw,))
    stored = case.original.store.find_observation(raw.raw_event_id)
    assert stored is not None
    captured = processing_input.capture_original(stored)
    lifecycle = steps.CoreLifecycleStep(
        content_byte_length=len(raw.payload), content_digest=hashlib.sha256(raw.payload).hexdigest(),
        translator_version=TRANSLATOR, decision=records.RecordedTranslationDecision.TRANSLATED, facts=(fact,),
    )
    activity = steps.CoreActivityStep(
        source=captured.source, content_snapshot=captured.content_snapshot, translator_version=TRANSLATOR,
        decision=records.RecordedTranslationDecision.IGNORED_NONSEMANTIC,
    )
    proposal = interpretations.InterpretationProposal(
        format_version=2, binding=fixtures.binding(case, stored), translator_version=TRANSLATOR,
        decision=records.RecordedTranslationDecision.TRANSLATED, facts=(fact,), steps=(lifecycle, activity),
    )
    return interpretations.InterpretationCommit(completed_at=raw.observed_at + 1, proposal=proposal)


def column(case: fixtures.InterpretationCase, query: str) -> tuple[str, ...]:
    """Read the first column of one query.

    Returns:
        The values in query order.

    """
    with case.store.database.read() as connection:
        found = connection.execute(query).fetchall()
    return tuple(str(row[0]) for row in found)
