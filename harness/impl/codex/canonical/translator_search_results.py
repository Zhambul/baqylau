# Copyright (c) 2026 Zhambyl Yermagambet
"""Link the results of a Codex web search to the code mode call that made it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.canonical.record_tool_records import ToolRecord

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from harness.impl.codex.ids_session_types import CodexCallId


def searching_call(
    candidates: Sequence[CodexCallId],
    call_records: Mapping[tuple[str, str], object],
    source_key: str,
    query: str,
) -> CodexCallId:
    """Return the open web call whose arguments contain the query of the search.

    One script can make more than one web call. The query tells which call made
    the search.

    Returns:
        That call, or the first open call when no arguments contain the query.

    """
    for candidate in candidates:
        call_record = call_records.get((source_key, candidate))
        if isinstance(call_record, ToolRecord) and query in call_record.args:
            return candidate
    return candidates[0]


def joined_results(earlier: str | None, text: str) -> str:
    """Add the results of one more search to the results of a call.

    A call with two queries makes two searches.

    Returns:
        The results of all searches of the call.

    """
    return text if earlier is None else f"{earlier}\n\n{text}"
