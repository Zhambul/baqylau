# Copyright (c) 2026 Zhambyl Yermagambet
"""Check old summaries against the original token count without changing history."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain.actor_state import ActorUsage
from domain.usage import TokenUsage
from repository.contract.session_data import SessionDataChanges
from repository.mapper import raw_payloads
from tests import canonical_sessiondata_api_values as fixture
from tests.harness_names import CODEX_HARNESS

if TYPE_CHECKING:
    from repository.impl.sqlite.session_data import SqliteSessionDataRepository

CACHE_READS = 20
REPORT = (
    b'{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":'
    b'{"input_tokens":100,"cached_input_tokens":20,"output_tokens":5,"total_tokens":105}}}}'
)


def _record(store: SqliteSessionDataRepository, report: bytes) -> None:
    payload, codec = raw_payloads.stored(report)
    with store.sqlite_database.write() as connection:
        connection.execute(
            "INSERT INTO raw_events(raw_event_id, session_id, actor_id, harness, source_type, source_identity, "
            "source_name, source_position, observed_at, encoding, payload, payload_codec) "
            "VALUES ('raw', ?, ?, ?, 'rollout', 'source', 'file', '1', 1, 'json', ?, ?)",
            (fixture.SESSION, fixture.LEAD, CODEX_HARNESS, payload, codec),
        )
        connection.execute(
            "INSERT INTO canonical_events(event_id, schema_version, event_type, session_id, actor_id, harness, "
            "accepted_at, payload) VALUES ('usage', 19, 'usage.reported', ?, ?, ?, 1, '{}')",
            (fixture.SESSION, fixture.LEAD, CODEX_HARNESS),
        )
        connection.execute(
            "INSERT INTO interpretation_events(event_id, raw_event_id, event_order, storage_result) "
            "VALUES ('usage', 'raw', 0, 'accepted')",
        )


@pytest.mark.parametrize(("stored", "report", "expected"), [
    (100, REPORT, 80),
    (80, REPORT, 80),
    (101, REPORT, 101),
    (100, REPORT.replace(b"105", b"125"), 100),
    (100, b"{}", 100),
])
def test_only_confirmed_duplicate_counts_change(
    session_data_store: SqliteSessionDataRepository, stored: int, report: bytes, expected: int,
) -> None:
    """A low cache hit rate can put fresh input above cache reads in a correct summary."""
    _record(session_data_store, report)
    tokens = TokenUsage(input_tokens=stored, output_tokens=5, cache_read_tokens=CACHE_READS)
    actor = replace(fixture.ACTOR, usage=ActorUsage(tokens))
    changes = SessionDataChanges(session=replace(fixture.FACTS, harness=CODEX_HARNESS), actors=(actor,))
    session_data_store.apply(fixture.SESSION, changes, 1)
    summary = session_data_store.session_usage(())[0]
    assert summary.actors[0].usage.tokens == replace(tokens, input_tokens=expected)
    original = session_data_store.read(fixture.SESSION)
    assert original is not None
    assert original.actors[0].usage.tokens == tokens
