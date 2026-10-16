# Copyright (c) 2026 Zhambyl Yermagambet
"""Find a pending Codex shell call far back, and read no record when the rollout has no call of the command."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

from harness import file_blocks
from harness.impl.codex.canonical import rollout
from harness.impl.codex.canonical.translator_selection_events import recover_pending_exec

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

SMALL_BLOCK_BYTES = 89
FILLER_COUNT = 40
COMMAND = "sleep 30"
FAR_CALL = "call_far"
CALL = (
    '{"type":"response_item","payload":{"type":"custom_tool_call","name":"exec","call_id":"call_far",'
    r'"input":"tools.exec_command({\"cmd\":\"sleep 30\"})"}}'
    "\n"
)
RESULT = (
    '{"type":"response_item","payload":{"type":"custom_tool_call_output","call_id":"call_far",'
    r'"output":"{\"exit_code\":0,\"output\":\"done\"}"}}'
    "\n"
)
# A message that has the words of the command, but that calls nothing.
MESSAGE = (
    '{"type":"response_item","payload":{"type":"message","role":"user",'
    '"content":[{"type":"input_text","text":"Please sleep 30 seconds."}]}}\n'
)
FILLER = (
    '{"type":"response_item","payload":{"type":"message","role":"assistant",'
    '"content":[{"type":"output_text","text":"Waiting."}]}}\n'
)


def _rollout(path: Path, *lines: str) -> int:
    content = "".join(lines)
    path.write_text(content, encoding="utf-8")
    return len(content)


def test_far_call_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find a call that waits far back, and no call that its result finished."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path = tmp_path / "rollout.jsonl"
    end_position = _rollout(path, MESSAGE, CALL, *(FILLER,) * FILLER_COUNT, MESSAGE)

    found = recover_pending_exec(str(path), end_position, {COMMAND})
    finished_end = _rollout(path, MESSAGE, CALL, *(FILLER,) * FILLER_COUNT, RESULT)

    assert found is not None
    assert (found.call_id, found.cmd) == (FAR_CALL, COMMAND)
    assert recover_pending_exec(str(path), len(MESSAGE), {COMMAND}) is None
    assert recover_pending_exec(str(path), finished_end, {COMMAND}) is None


def test_absent_command_reads_no_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give no call at once when no line before the position has the words of the command."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path = tmp_path / "rollout.jsonl"
    end_position = _rollout(path, CALL, *(FILLER,) * FILLER_COUNT, MESSAGE)

    with patch.object(rollout, "parse_line") as parse:
        assert recover_pending_exec(str(path), end_position, {"make lint"}) is None
        parse.assert_not_called()
