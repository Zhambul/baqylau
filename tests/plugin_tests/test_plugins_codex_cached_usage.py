# Copyright (c) 2026 Zhambyl Yermagambet
"""Count the cached input of Codex once."""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING

from domain import event_telemetry
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.harness_names import CODEX_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tests.plugin_tests.support_values import JsonValue

# A token count of a real rollout of 2026-09-22: its total is input plus output.
NATIVE_USAGE: Mapping[str, JsonValue] = MappingProxyType({
    fixture.INPUT_TOKENS_ID: 59554,
    "cached_input_tokens": 25344,
    fixture.OUTPUT_TOKENS_ID: 307,
    "reasoning_output_tokens": 0,
    "total_tokens": 59861,
})
UNCACHED_INPUT_TOKENS = 34210
CACHED_INPUT_TOKENS = 25344
OUTPUT_TOKENS = 307


def test_codex_cached_input_is_counted_once() -> None:
    """Keep the cached input of Codex out of its canonical input.

    Codex counts its cached input inside `input_tokens`. The canonical input
    excludes cache reads, as each view adds the input, the output and the
    cache reads.
    """
    translator = CodexCanonicalTranslator()
    translator.translate(raw_event(
        {fixture.TYPE_FIELD: "session_meta", fixture.PAYLOAD_FIELD: {"cwd": fixture.WORK_PATH}},
        harness=CODEX_HARNESS, source_type=fixture.ROLLOUT_SOURCE, raw_event_id="session", source_position="0",
    ))
    usage = translator.translate(raw_event(
        {fixture.TYPE_FIELD: fixture.EVENT_MSG_ID, fixture.PAYLOAD_FIELD: {fixture.TYPE_FIELD: "token_count", "info": {
            "total_token_usage": dict(NATIVE_USAGE), "last_token_usage": dict(NATIVE_USAGE),
            "model_context_window": 258400,
        }}},
        harness=CODEX_HARNESS, source_type=fixture.ROLLOUT_SOURCE, raw_event_id="usage",
    ))
    tokens = payloads(usage, event_telemetry.UsageReported)[0].payload.tokens
    assert (tokens.input_tokens, tokens.cache_read_tokens, tokens.output_tokens) == (
        UNCACHED_INPUT_TOKENS, CACHED_INPUT_TOKENS, OUTPUT_TOKENS,
    )
