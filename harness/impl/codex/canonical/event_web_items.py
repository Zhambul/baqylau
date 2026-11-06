# Copyright (c) 2026 Zhambyl Yermagambet
"""Convert a completed Codex web action item."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.canonical import record_terminal_records

if TYPE_CHECKING:
    from collections.abc import Iterable

    from harness.impl.codex.canonical import record_web_items

WEB_SEARCH_KIND = "web.search"
WEB_SEARCH_TYPE = "WebSearch"
SEARCH_ACTION = "search"


def web_action_completed(
    web_action_item: record_web_items.WebActionItem,
) -> record_terminal_records.SearchResultsRecord | record_terminal_records.CoveredItemRecord:
    """Convert one completed web action item.

    Only a search gives a record. The record of the call gives the fact of
    each other web action, and its text (an opened page has no text here).

    Returns:
        The results of a search, or a covered-item record.

    """
    is_web_action = web_action_item.type == WEB_SEARCH_TYPE or web_action_item.kind == WEB_SEARCH_KIND
    action = web_action_item.action
    if not is_web_action or action is None or action.type != SEARCH_ACTION:
        return record_terminal_records.CoveredItemRecord()
    text = results_text(web_action_item.web_results or ())
    if not text:
        return record_terminal_records.CoveredItemRecord()
    return record_terminal_records.SearchResultsRecord(query=web_action_item.query or "", text=text)


def results_text(web_results: Iterable[record_web_items.WebResult]) -> str:
    """Return the title, the address and the snippet of each result.

    Returns:
        One paragraph for each result, in the order of the search.

    """
    paragraphs = (
        "\n".join(part for part in (web_result.title, web_result.url, web_result.snippet) if part)
        for web_result in web_results
    )
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph)
