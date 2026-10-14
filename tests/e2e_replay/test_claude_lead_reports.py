# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay what Claude Code reports about the lead after a command."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

# The context size that the compaction boundary of the fixture reports.
CONTEXT_AFTER_COMPACTION = 17552


# Harness limit: claude_code only. The compaction boundary record is Claude Code's.
def test_compaction_shows_the_context_after_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show the context size that the compaction boundary reports.

    A manual or idle compaction has no reply after it. Before, the context
    meter kept the size from before the compaction until the next reply.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_compaction_tokens.jsonl")
    context = files.actor(LEAD).context
    assert not context.compacting
    assert context.used_tokens == CONTEXT_AFTER_COMPACTION


# Harness limit: claude_code only. The /model picker text is Claude Code's.
def test_model_picker_keeps_the_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show the version of the model that the /model picker printed.

    Before, only the first word counted, so "Sonnet 5.5" showed as the alias
    name "sonnet-5" until the next reply.
    """
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    files.play("steps_claude_model_picker.jsonl")
    model = files.actor(LEAD).model
    assert model is not None
    assert model.display_name == "sonnet-5.5"
