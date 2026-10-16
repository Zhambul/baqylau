# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the same Codex call and process call with a byte search as with a parse of each earlier line."""

from __future__ import annotations

from itertools import accumulate
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from harness import file_blocks
from harness.impl.codex.canonical import rollout_words, translator_history_search, translator_recovery
from harness.impl.codex.canonical.translator_started_events import call_from_line
from harness.impl.codex.ids_session_types import CodexCallId, CodexShellId

if TYPE_CHECKING:
    from collections.abc import Iterable

    from harness.impl.codex.canonical.translator_batch_results import ProcessResult

FILLER = b'{"type":"response_item","payload":{"type":"message","role":"assistant","content":[]}}\n'
FILLER_COUNT = 30
SMALL_BLOCK_BYTES = 97
BATCH_FIXTURE = Path(__file__).parent / "e2e" / "fixtures" / "audit_command_batch.jsonl"
FILLERS = (FILLER,) * FILLER_COUNT
PROCESS = CodexShellId("53920")
PROCESS_IDS = tuple(map(CodexShellId, ("53920", "5392", "0", "missing", "")))
CALL_IDS = tuple(map(CodexCallId, ("batch-one", "batch-one:1", "batch-one:2", "wait-one", "x:1", ":")))


def _rollout(tmp_path: Path) -> tuple[str, list[int]]:
    """Write the batch call and its result far from the later lines that name the process.

    Returns:
        The path and the position where each line starts, and the end of the file.

    """
    batch_call, batch_output, *later = BATCH_FIXTURE.read_bytes().splitlines(keepends=True)
    lines = (batch_call, *FILLERS, batch_output, *FILLERS, *later)
    path = tmp_path / "rollout.jsonl"
    path.write_bytes(b"".join(lines))
    return str(path), [0, *accumulate(map(len, lines))]


def _process_call_by_lines(path: str, end_position: int, process_id: CodexShellId) -> object:
    matches: dict[CodexCallId, ProcessResult] = {}
    for line in translator_recovery.backward_lines(path, end_position):
        found = translator_recovery.process_shell_call_from_line(line, process_id, matches)
        if found is not None:
            return found
    return None


def _first_call(lines: Iterable[bytes], call_id: CodexCallId) -> object:
    calls = (call_from_line(line, call_id) for line in lines)
    return next((call for call in calls if call is not None), None)


def _assert_same_calls(path: str, end_position: int) -> None:
    for process_id in PROCESS_IDS:
        expected = _process_call_by_lines(path, end_position, process_id)
        assert translator_history_search.process_shell_call(path, end_position, process_id) == expected
    for call_id in CALL_IDS:
        found = _first_call(translator_history_search.call_lines(path, end_position, call_id), call_id)
        assert found == _first_call(translator_recovery.backward_lines(path, end_position), call_id)


@pytest.mark.parametrize("max_words", [rollout_words.MAX_SEARCH_WORDS, 0])
def test_search_gives_the_calls_of_each_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, max_words: int) -> None:
    """Give the same process call and tool call before each line. With no search words, each line comes."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    monkeypatch.setattr(rollout_words, "MAX_SEARCH_WORDS", max_words)
    path, starts = _rollout(tmp_path)
    for end_position in starts:
        _assert_same_calls(path, end_position)


def test_process_search_skips_lines_with_no_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip each line that has neither the process id nor a call id that a result names."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path, starts = _rollout(tmp_path)
    examined = Mock(wraps=translator_recovery.process_shell_call_from_line)
    monkeypatch.setattr(translator_recovery, "process_shell_call_from_line", examined)

    recovered = translator_history_search.process_shell_call(path, starts[-1], PROCESS)

    assert recovered is not None
    assert recovered.call_id == CodexCallId("batch-one:1")
    assert examined.call_count < FILLER_COUNT
