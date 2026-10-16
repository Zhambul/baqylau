# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the earlier rollout lines of a call or of a process with a byte search.

A daemon that starts again has no memory of the earlier rollout. A search
from a position backwards finds the call that a later record names. Codex
writes a call id and a process id as they are, so only the lines that have
the id need a parse.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness import file_lines
from harness.impl.codex.canonical import rollout_words, translator_recovery

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from harness.impl.codex.canonical.record_tool_records import ExecRecord
    from harness.impl.codex.canonical.translator_batch_results import ProcessResult
    from harness.impl.codex.ids_session_types import CodexCallId, CodexShellId

LINE_ENDINGS = b"\r\n"


def call_lines(source_path: str, end_position: int, call_id: CodexCallId) -> Iterator[bytes]:
    """Read, from a position backwards, the lines that can make a call.

    The line of a call has its native call id. A command in a batch has the id
    `<batch id>:<index>`, and the line of the batch has the batch id. So the
    line has the longest word of the id before its first `:`.

    Yields:
        Lines without line endings, until the file starts or a read fails.

    """
    needle = rollout_words.longest_word(call_id.partition(":")[0])
    for line in file_lines.last_lines_with(source_path, (needle,), end_position):
        yield line.content.rstrip(LINE_ENDINGS)


def process_shell_call(source_path: str, end_position: int, process_id: CodexShellId) -> ExecRecord | None:
    """Find, from a position backwards, the shell call that started a process.

    Only two types of line change the search: a result that has the process
    id, and a call that a later result names. So the search words are the
    process id and the ids of the calls that the results name.

    Returns:
        The matching call, or None if no line before the position identifies it.

    """
    # False: the typed result carried the process id. True: the wrapper
    # printed a process reference, valid only when the call says that it
    # can print `r.session_id`.
    # A batch keeps its result until the original call proves the order.
    result_calls: dict[CodexCallId, ProcessResult] = {}
    needles = _process_words(process_id, result_calls)
    named_calls = 0
    for line in file_lines.last_lines_with(source_path, needles, end_position):
        call_record = translator_recovery.process_shell_call_from_line(
            line.content.rstrip(LINE_ENDINGS), process_id, result_calls,
        )
        if call_record is not None:
            return call_record
        # A result only adds calls, so the search words change only then.
        if len(result_calls) != named_calls:
            named_calls = len(result_calls)
            _replace(needles, _process_words(process_id, result_calls))
    return None


def _process_words(process_id: CodexShellId, result_calls: Mapping[CodexCallId, ProcessResult]) -> set[bytes]:
    call_words = (rollout_words.longest_word(call_id) for call_id in result_calls)
    return rollout_words.search_words({rollout_words.longest_word(process_id), *call_words})


def _replace(needles: set[bytes], words: set[bytes]) -> None:
    """Change the byte strings of a search in progress."""
    needles.clear()
    needles.update(words)
