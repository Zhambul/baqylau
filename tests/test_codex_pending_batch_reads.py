# Copyright (c) 2026 Zhambyl Yermagambet
"""Find which command of a Codex batch waits with a byte search, as with a parse of each line."""

from __future__ import annotations

from itertools import product
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from harness import file_blocks
from harness.impl.codex.canonical import rollout_words
from harness.impl.codex.canonical.translator_recovery import (
    _PendingExecRecovery,  # noqa: PLC2701 -- A parse of each line with the same recovery gives the expected wait.
)
from harness.impl.codex.canonical.translator_selection_events import recover_pending_exec

if TYPE_CHECKING:
    from harness.impl.codex.canonical.record_tool_records import ExecRecord

SMALL_BLOCK_BYTES = 89
BLOCK_SETTING = "BLOCK_BYTES"
FILLER = (
    b'{"type":"response_item","payload":{"type":"message","role":"assistant",'
    b'"content":[{"type":"output_text","text":"Waiting."}]}}\n'
)
FILLER_COUNT = 40
FILLERS = (FILLER,) * FILLER_COUNT
BATCH_FIXTURE = Path(__file__).parent / "e2e" / "fixtures" / "audit_command_batch.jsonl"
BATCH_COMMANDS = ({"sleep 30"}, {"printf ready"}, {"echo absent"})


def _batch_rollout(tmp_path: Path) -> tuple[str, list[bytes]]:
    batch_call, *later = BATCH_FIXTURE.read_bytes().splitlines(keepends=True)
    lines = [batch_call, *FILLERS, *later]
    path = tmp_path / "rollout.jsonl"
    path.write_bytes(b"".join(lines))
    return str(path), lines


def _prefixes(lines: list[bytes]) -> list[list[bytes]]:
    return [lines[:count] for count in range(len(lines) + 1)]


def _size(lines: list[bytes]) -> int:
    return sum(map(len, lines))


def _wait_by_lines(lines: list[bytes], command_texts: set[str]) -> ExecRecord | None:
    recovery = _PendingExecRecovery(command_texts, [])
    for line in lines:
        recovery.observe_line(line)
    return recovery.pending[0] if recovery.pending else None


@pytest.mark.parametrize("max_words", [rollout_words.MAX_SEARCH_WORDS, 0])
def test_batch_results_give_the_same_wait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, max_words: int) -> None:
    """Give the wait of a parse of each line before each line. With no search words, each line comes."""
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    monkeypatch.setattr(rollout_words, "MAX_SEARCH_WORDS", max_words)
    path, lines = _batch_rollout(tmp_path)
    for earlier_lines, command_texts in product(_prefixes(lines), BATCH_COMMANDS):
        expected = _wait_by_lines(earlier_lines, command_texts)
        assert recover_pending_exec(path, _size(earlier_lines), command_texts) == expected


def test_a_batch_result_finishes_a_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find the result of a batch by its id, also when the result does not have the command words.

    A running command of the batch waits, and a command with an exit does not.
    """
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    path, lines = _batch_rollout(tmp_path)
    end_position = _size(lines)

    waiting = recover_pending_exec(path, end_position, {"sleep 30"})

    assert waiting is not None
    assert waiting.call_id == "batch-one:1"
    assert recover_pending_exec(path, end_position, {"printf ready"}) is None
