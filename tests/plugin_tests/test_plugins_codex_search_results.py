# Copyright (c) 2026 Zhambyl Yermagambet
"""A Codex search fact has the results that the search returned.

In code mode, a script makes a web search and prints what it wants. In the
e2e of 2026-11-06, the script of a subagent printed only "searched", and the
search fact had that word as its result. The `web.search` item of the search
has the results, so the search fact now gets them.
"""

from __future__ import annotations

import json
from types import MappingProxyType
from typing import TYPE_CHECKING

from domain import event_resource
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.plugin_tests import codex_rollout_support as lines, codex_web_records as records, vocabulary as fixture
from tests.plugin_tests.support_events import payloads
from tests.plugin_tests.support_values import text_of

if TYPE_CHECKING:
    from pathlib import Path

    from harness.models.raw_events import TranslationResult
    from tests.plugin_tests.support_values import JsonValue

QUERY = "IANA Example Domain reserved"
SECOND_QUERY = "IANA example domains help"
RESERVED_PAGE = "https://www.iana.org/domains/reserved"
HELP_PAGE = "https://www.iana.org/help/example-domains"
RESERVED_TITLE = "IANA-managed Reserved Domains"
RESERVED_SNIPPET = "These domains may be used as illustrative examples in documents."
HELP_TITLE = "Example Domains"
RESERVED_RESULT = MappingProxyType({
    fixture.TITLE_FIELD: RESERVED_TITLE, fixture.URL_FIELD: RESERVED_PAGE, "snippet": RESERVED_SNIPPET,
})
HELP_RESULT = MappingProxyType({fixture.TITLE_FIELD: HELP_TITLE, fixture.URL_FIELD: HELP_PAGE})
PAGE_RESULT = MappingProxyType({
    fixture.TITLE_FIELD: "Example Domain", fixture.URL_FIELD: "https://example.com/", "snippet": "Total lines: 1",
})
PAGE_TEXT = "Example Domain. This domain is for use in documentation examples."
# The script of a subagent in the e2e of 2026-11-06 printed only this word.
SEARCHED = json.dumps("searched")
OPEN_ARGUMENTS = '{open:[{ref_id:"https://example.com"}]}'
EXPECTED_RESULTS = f"{RESERVED_TITLE}\n{RESERVED_PAGE}\n{RESERVED_SNIPPET}\n\n{HELP_TITLE}\n{HELP_PAGE}"


def test_a_search_fact_has_the_search_results(tmp_path: Path) -> None:
    """Give the search fact the results of the search, not the word that the script printed."""
    search_call = records.web_call(records.search_arguments(QUERY), SEARCHED)
    search_item = records.web_item(QUERY, "search", (RESERVED_RESULT, HELP_RESULT))
    documents = [search_call, search_item, records.web_output("searched")]
    translations = _translations(tmp_path, documents)

    assert translations[1].decision == fixture.IGNORED_NONSEMANTIC
    assert _result_texts(translations, event_resource.SearchPerformed) == [EXPECTED_RESULTS]


def test_a_call_with_two_queries_has_both_results(tmp_path: Path) -> None:
    """Give one call with two queries the results of both searches."""
    documents = [
        records.web_call(records.search_arguments(QUERY, SECOND_QUERY), SEARCHED),
        records.web_item(QUERY, "search", (RESERVED_RESULT,)),
        records.web_item(SECOND_QUERY, "search", (HELP_RESULT,)),
        records.web_output("searched"),
    ]

    search_results = _result_texts(_translations(tmp_path, documents), event_resource.SearchPerformed)

    assert len(search_results) == 1
    assert RESERVED_PAGE in search_results[0] and HELP_PAGE in search_results[0]


def test_an_opened_page_keeps_the_printed_text(tmp_path: Path) -> None:
    """Keep the printed text as the result of a page fetch, because its item has no page text."""
    page_item = records.web_item("https://example.com", "openPage", (PAGE_RESULT,))
    documents = [records.web_call(OPEN_ARGUMENTS, "r"), page_item, records.web_output(PAGE_TEXT)]

    fetch_results = _result_texts(_translations(tmp_path, documents), event_resource.WebFetched)

    assert fetch_results == [PAGE_TEXT]


def _translations(tmp_path: Path, documents: list[JsonValue]) -> list[TranslationResult]:
    translator = CodexCanonicalTranslator()
    return [translator.translate(line) for line in lines.rollout_lines(tmp_path, documents)]


def _result_texts(
    translations: list[TranslationResult],
    payload_type: type[event_resource.SearchPerformed | event_resource.WebFetched],
) -> list[str]:
    found = [event.payload for translation in translations for event in payloads(translation, payload_type)]
    return [text_of(payload.result) for payload in found if payload.result]
