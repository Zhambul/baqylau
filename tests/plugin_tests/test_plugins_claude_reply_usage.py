# Copyright (c) 2026 Zhambyl Yermagambet
"""Count the usage of one Claude reply once, with its final output tokens."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.event_telemetry import ContextReported, UsageReported
from domain.usage import TokenUsage
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from harness.models.raw_events import RawEvent
    from tests.plugin_tests.support_values import JsonValue

INPUT_TOKENS = 2
CACHE_READS = 9931
CACHE_WRITES = 9841
STREAM_OUTPUT = 6
FINAL_OUTPUT = 397
FIRST_CALL_CACHE_READS = 91128
FIRST_CALL_CACHE_WRITES = 9053
LAST_CALL_CACHE_READS = 100181
LAST_CALL_CACHE_WRITES = 2748
PROMPT_TOKENS = TokenUsage(input_tokens=INPUT_TOKENS, cache_read_tokens=CACHE_READS, cache_write_tokens=CACHE_WRITES)


def test_final_output_tokens_win() -> None:
    """Keep the output tokens of the record that ends the reply.

    Claude Code 2.1.296 writes one record for each content block. Each early
    record has the streaming usage, and only the record with a stop reason has
    the final output tokens. The store keeps the first fact of each name.
    """
    stored = _stored(
        _assistant(1, None, _usage(STREAM_OUTPUT, CACHE_READS, CACHE_WRITES)),
        _assistant(2, None, _usage(STREAM_OUTPUT, CACHE_READS, CACHE_WRITES)),
        _assistant(3, "tool_use", _usage(FINAL_OUTPUT, CACHE_READS, CACHE_WRITES)),
    )

    assert _total(stored) == TokenUsage(
        input_tokens=INPUT_TOKENS,
        output_tokens=FINAL_OUTPUT,
        cache_read_tokens=CACHE_READS,
        cache_write_tokens=CACHE_WRITES,
    )


def test_interrupted_reply_keeps_prompt_tokens() -> None:
    """Keep the input and cache tokens of a reply that never got a stop reason.

    A reply that the user interrupts has only streaming records. Its output
    count is not final, but its input and cache counts are.
    """
    stored = _stored(
        _assistant(1, None, _usage(STREAM_OUTPUT, CACHE_READS, CACHE_WRITES)),
        _assistant(2, None, _usage(STREAM_OUTPUT, CACHE_READS, CACHE_WRITES)),
    )

    assert _total(stored) == PROMPT_TOKENS


def test_context_is_the_last_model_call() -> None:
    """Use the last model call of a reply as its context size.

    A reply that called the model two times reports the sum of both calls. The
    context that the model saw at the end is the last call only.
    """
    usage = _usage(
        FINAL_OUTPUT,
        FIRST_CALL_CACHE_READS + LAST_CALL_CACHE_READS,
        FIRST_CALL_CACHE_WRITES + LAST_CALL_CACHE_WRITES,
    )
    usage["iterations"] = [
        {**_usage(1, FIRST_CALL_CACHE_READS, FIRST_CALL_CACHE_WRITES), fixture.TYPE_FIELD: "message"},
        {**_usage(1, LAST_CALL_CACHE_READS, LAST_CALL_CACHE_WRITES), fixture.TYPE_FIELD: "message"},
    ]
    stored = _stored(_assistant(1, "end_turn", usage))

    assert [fact.payload.used_tokens for fact in stored if isinstance(fact.payload, ContextReported)] == [
        INPUT_TOKENS + LAST_CALL_CACHE_WRITES + LAST_CALL_CACHE_READS,
    ]


def _usage(output_tokens: int, cache_reads: int, cache_writes: int) -> dict[str, JsonValue]:
    return {
        fixture.INPUT_TOKENS_ID: INPUT_TOKENS,
        fixture.OUTPUT_TOKENS_ID: output_tokens,
        "cache_read_input_tokens": cache_reads,
        "cache_creation_input_tokens": cache_writes,
        "cache_creation": {"ephemeral_5m_input_tokens": cache_writes, "ephemeral_1h_input_tokens": 0},
    }


def _assistant(index: int, stop_reason: str | None, usage: dict[str, JsonValue]) -> RawEvent:
    record: JsonValue = {
        fixture.TYPE_FIELD: fixture.ASSISTANT,
        fixture.UUID_FIELD: f"record-{index}",
        fixture.MESSAGE_FIELD: {
            fixture.ID_FIELD: "reply-one",
            fixture.MODEL: fixture.CLAUDE_OPUS_FOUR_EIGHT,
            fixture.CONTENT_FIELD: [{fixture.TYPE_FIELD: fixture.TEXT_FIELD, fixture.TEXT_FIELD: "Let me look."}],
            fixture.STOP_REASON_FIELD: stop_reason,
            "usage": usage,
        },
    }
    return raw_event(
        record, harness=CLAUDE_CODE_HARNESS, source_type=fixture.TRANSCRIPT_SOURCE, raw_event_id=f"reply-{index}",
    )


def _stored(*records: RawEvent) -> list[CanonicalEvent[EventPayload]]:
    translator = ClaudeCanonicalTranslator()
    kept: dict[str, CanonicalEvent[EventPayload]] = {}
    for record in records:
        for canonical in translator.translate(record).canonical_events:
            kept.setdefault(canonical.event_id, canonical)
    return list(kept.values())


def _total(stored: list[CanonicalEvent[EventPayload]]) -> TokenUsage:
    reported = [fact.payload.tokens for fact in stored if isinstance(fact.payload, UsageReported)]
    return sum(reported, TokenUsage())
