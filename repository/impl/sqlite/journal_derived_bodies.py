# Copyright (c) 2026 Zhambyl Yermagambet
"""Make again the journal bodies that other tables keep.

A journal does not store a body that the store keeps in another table: the
raw input and the content of its own original, and each fact that it links.
`derived_bodies` makes these bodies again from the raw event and the linked
facts, the same way the interpretation made them. The journal writer leaves
out each body that is equal to one of them, and the expansion adds them back.
A body that is different from its derived form, for example a later
rendering of a deduplicated fact, is stored.

In one day of journals the derived bodies were nearly all of the 1.5 GB of
bodies. Their digest keys are random, so each body also wrote two index
pages at random places.
"""

import sqlite3
from dataclasses import replace

from baqylau_extension_api.models.canonical import CanonicalFact
from baqylau_extension_api.models.content import MAX_CONTENT_BYTES

from domain.ids import RawEventId
from extensions.mapper.core_events import public_candidate
from extensions.models import processing_input
from extensions.models.interpretation_bodies import (
    CANONICAL_FACT_KIND,
    CONTENT_BUNDLE_KIND,
    RAW_INPUT_KIND,
    BodyStore,
)
from repository.impl.sqlite import interpretation_codec, observation_codec, rows
from repository.mapper import facts as mapper

_LINKED_FACTS_SQL = (
    "SELECT fact.* FROM interpretation_events AS link "
    "JOIN canonical_events AS fact USING(history_revision, event_id) "
    "WHERE link.history_revision=? AND link.raw_event_id=? ORDER BY link.event_order"
)


def derived_bodies(connection: sqlite3.Connection, history_revision: str, raw_event_id: RawEventId) -> BodyStore:
    """Encode the bodies of one journal that other tables keep, as the journal names them.

    Returns:
        The raw input and content of the original, and each linked fact.

    """
    store = BodyStore()
    row = connection.execute("SELECT * FROM raw_events WHERE raw_event_id=?", (raw_event_id,)).fetchone()
    original = None if row is None else observation_codec.stored_observation(row)
    # Content above the limit has no raw input body: its journal records it as unavailable.
    if original is not None and len(processing_input.original_bytes(original)) <= MAX_CONTENT_BYTES:
        captured = processing_input.capture_original(original)
        store.intern(captured.source, RAW_INPUT_KIND)
        store.intern(captured.content_snapshot, CONTENT_BUNDLE_KIND)
    for fact_row in connection.execute(_LINKED_FACTS_SQL, (history_revision, raw_event_id)).fetchall():
        store.intern(_linked_fact(fact_row, raw_event_id), CANONICAL_FACT_KIND)
    return store


def _linked_fact(row: sqlite3.Row, raw_event_id: RawEventId) -> CanonicalFact:
    if row["session_id"] is None:
        return interpretation_codec.stored_fact(row).fact
    # The stored core row has no source links. A proposal names its own raw event.
    event = replace(mapper.row_canonical_event(rows.canonical_event(row)), raw_event_ids=(raw_event_id,))
    return public_candidate(event)
