# Copyright (c) 2026 Zhambyl Yermagambet
"""A Codex WebSearch item is known, and the record of its call gives the one search fact."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import event_resource
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.plugin_tests import codex_rollout_support as lines, vocabulary as fixture
from tests.plugin_tests.support_events import payloads
from tests.plugin_tests.support_values import text_of
from tests.plugin_tests.tool_translation_support import completed_codex_item

if TYPE_CHECKING:
    from pathlib import Path

    from harness.models.raw_events import TranslationResult
    from tests.plugin_tests.support_values import JsonValue

QUERY = "site:developers.openai.com/codex reasoning summaries"
CALL_ID = "call-web"


def test_web_search_item_is_covered(tmp_path: Path) -> None:
    """Know the WebSearch item of a web search, and give one search fact.

    Codex writes an `item_completed` WebSearch item for each `web.run` call
    (codex-cli 0.142.5 to 0.147). Before, the item was `ignored_unknown`.
    The call already gives the search fact, so the item gives none.
    """
    rollout = lines.rollout_lines(tmp_path, [_web_run_call(), _web_search_item(), _web_run_output()])
    translator = CodexCanonicalTranslator()

    translations = [translator.translate(line) for line in rollout]

    assert translations[1].decision == fixture.IGNORED_NONSEMANTIC
    assert _search_queries(translations) == [QUERY]


def _web_run_call() -> JsonValue:
    script = f"const r = await tools.web__run({{search_query:[{{q:{json.dumps(QUERY)}}}]}}); text(r);"
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_ID,
            fixture.NAME_FIELD: fixture.EXEC,
            fixture.CALL_ID_FIELD: CALL_ID,
            fixture.INPUT_FIELD: script,
        },
    }


def _web_search_item() -> JsonValue:
    # The shape of a real item of codex-cli 0.147.
    return completed_codex_item({
        fixture.TYPE_FIELD: "WebSearch",
        fixture.ID_FIELD: "exec-266a9e2c-8f3a-4732-be8b-cfdbaa0e2498",
        fixture.QUERY_FIELD: QUERY,
        "action": {fixture.TYPE_FIELD: "search", fixture.QUERY_FIELD: QUERY},
        "results": [{fixture.TYPE_FIELD: "text_result", fixture.URL_FIELD: "https://developers.openai.com"}],
    })


def _web_run_output() -> JsonValue:
    texts = (fixture.SCRIPT_COMPLETED_OUTPUT_TEXT, "GPT-5-Codex Model")
    output: list[JsonValue] = [{fixture.TYPE_FIELD: fixture.INPUT_TEXT_ID, fixture.TEXT_FIELD: text} for text in texts]
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_OUTPUT_ID,
            fixture.CALL_ID_FIELD: CALL_ID,
            fixture.OUTPUT_FIELD: output,
        },
    }


def _search_queries(translations: list[TranslationResult]) -> list[str]:
    searches = (payloads(translation, event_resource.SearchPerformed) for translation in translations)
    return [text_of(search.payload.query) for found in searches for search in found]
