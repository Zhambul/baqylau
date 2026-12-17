# Copyright (c) 2026 Zhambyl Yermagambet
"""Check old Codex summaries that can include cache reads in two counters."""

from __future__ import annotations

import zlib
from dataclasses import replace
from typing import TYPE_CHECKING

from pydantic import AliasPath, BaseModel, Field

from domain.actor_state import ActorUsage
from domain.usage import TokenUsage
from repository.impl.sqlite.history_checks import DEFAULT_HISTORY
from repository.mapper import documents, raw_payloads

if TYPE_CHECKING:
    import sqlite3

    from domain.ids import HarnessName


class _Totals(BaseModel):
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    total_tokens: int


class _Report(BaseModel):
    totals: _Totals = Field(validation_alias=AliasPath("payload", "info", "total_token_usage"))


def actor_usage(connection: sqlite3.Connection, harness: HarnessName, row: sqlite3.Row) -> ActorUsage:
    """Remove duplicate cache reads only when the original report confirms all counters.

    Returns:
        The usage for Insights. The stored actor and history stay unchanged.

    """
    usage = documents.decode_document(ActorUsage, row["usage"])
    tokens = usage.tokens
    if harness != "codex" or not (0 < tokens.cache_read_tokens <= tokens.input_tokens):
        return usage
    if usage.cumulative_base_internal != TokenUsage():
        return usage
    if tokens.cache_write_tokens or tokens.one_hour_cache_write_tokens:
        return usage
    # Old and new reports have the same schema version. The input count alone is ambiguous.
    original = _original_totals(connection, row)
    expected = _Totals(
        input_tokens=tokens.input_tokens,
        cached_input_tokens=tokens.cache_read_tokens,
        output_tokens=tokens.output_tokens,
        total_tokens=tokens.input_tokens + tokens.output_tokens,
    )
    if original != expected:
        return usage
    fresh = replace(tokens, input_tokens=tokens.input_tokens - tokens.cache_read_tokens)
    return replace(usage, tokens=fresh)


def _original_totals(connection: sqlite3.Connection, row: sqlite3.Row) -> _Totals | None:
    report = connection.execute(
        "SELECT raw.payload, raw.payload_codec FROM raw_events AS raw "
        "WHERE raw.harness='codex' AND raw.source_type='rollout' AND raw.raw_event_id=("
        "SELECT link.raw_event_id FROM interpretation_events AS link "
        "WHERE link.history_revision=? AND link.storage_result='accepted' AND link.event_id=("
        "SELECT fact.event_id FROM canonical_events AS fact INDEXED BY index_canonical_session_type "
        "WHERE fact.history_revision=? AND fact.session_id=? AND fact.actor_id=? "
        "AND fact.event_type='usage.reported' AND fact.cursor<=? ORDER BY fact.cursor DESC LIMIT 1))",
        (DEFAULT_HISTORY, DEFAULT_HISTORY, row["session_id"], row["actor_id"], row["actor_revision"]),
    ).fetchone()
    if report is None:
        return None
    try:
        return _Report.model_validate_json(raw_payloads.restored(report["payload"], report["payload_codec"])).totals
    except (ValueError, zlib.error):
        return None
