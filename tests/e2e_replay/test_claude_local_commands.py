# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude slash commands and bash mode commands, which open no turn of their own."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.content import TextContent
from domain.event_conversation import MessageCreated, TurnStarted
from tests.e2e_replay import claude_turn_checks as checks, claude_turn_support as support
from tests.e2e_replay.claude_files_support import LEAD, ClaudeFiles

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

AWAITING_RESPONSE = "awaiting_response"
LOCAL_COMMANDS = "steps_claude_local_commands.jsonl"
NEXT_PROMPT = "steps_claude_prompt_after_command.jsonl"
# A Stop hook that comes before the records of its prompt finishes no turn;
# the answer finishes the turn. So only the finishes with a turn count.
FIRST_TURN = frozenset(("prompt-one",))
TWO_TURNS = frozenset(("prompt-one", "prompt-three"))


def _played(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *fixtures: str) -> ClaudeFiles:
    monkeypatch.setattr("engine.interpret.liveness.process_alive", lambda *_arguments: True)
    files = ClaudeFiles(tmp_path)
    for fixture in fixtures:
        files.play(fixture)
    return files


def _turns(files: ClaudeFiles) -> tuple[frozenset[str], frozenset[str]]:
    started, finished = checks.turn_ids(files.application)
    return frozenset(map(str, started)), frozenset(map(str, finished))


def _texts(files: ClaudeFiles) -> list[str]:
    return [
        fact.payload.content.text
        for fact in support.events(files.application)
        if isinstance(fact.payload, MessageCreated) and isinstance(fact.payload.content, TextContent)
    ]


# Harness limit: claude_code only. Only Claude Code writes its local commands in the transcript.
def test_local_command_opens_no_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the lead idle after `/advisor` and `/login`.

    A local command sends no model request. No answer and no Stop hook come,
    so a turn of the command would stay open. The command message stays visible.
    """
    files = _played(tmp_path, monkeypatch, LOCAL_COMMANDS)

    assert _turns(files) == (FIRST_TURN, FIRST_TURN)
    assert files.actor(LEAD).status == AWAITING_RESPONSE
    commands = [text for text in _texts(files) if text.startswith("/")]
    assert commands == ["/advisor", "/login"]


# Harness limit: claude_code only. Only Claude Code writes its local commands in the transcript.
def test_prompt_after_command_opens_its_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Open the turn of the next prompt, with that prompt as its prompt."""
    files = _played(tmp_path, monkeypatch, LOCAL_COMMANDS, NEXT_PROMPT)

    assert _turns(files) == (TWO_TURNS, TWO_TURNS)
    prompts = [
        str(fact.payload.prompt_message_id)
        for fact in support.events(files.application)
        if isinstance(fact.payload, TurnStarted)
    ]
    assert prompts == ["u0", "u5"]
    assert files.actor(LEAD).status == AWAITING_RESPONSE


# Harness limit: claude_code only. Only Claude Code writes its slash commands in the transcript.
def test_model_command_gets_one_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give a command that asks the model one turn with the prompt id of the command.

    The first answer opens the turn. A hook of the same prompt gets the same turn.
    """
    files = _played(tmp_path, monkeypatch, LOCAL_COMMANDS, "steps_claude_model_command.jsonl")

    assert _turns(files) == (TWO_TURNS, TWO_TURNS)
    assert files.actor(LEAD).status == AWAITING_RESPONSE


# Harness limit: claude_code only. Only Claude Code has a bash mode.
def test_bash_mode_opens_no_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the lead idle after a `!` command, and open the turn of the next prompt.

    Bash mode runs the command locally and sends no model request. The input
    and its output stay visible as messages.
    """
    files = _played(tmp_path, monkeypatch, "steps_claude_bash_mode.jsonl")

    assert _turns(files) == (FIRST_TURN, FIRST_TURN)
    assert files.actor(LEAD).status == AWAITING_RESPONSE
    bash_texts = [text for text in _texts(files) if text.startswith("<bash-")]
    assert bash_texts == [
        "<bash-input>git status</bash-input>",
        "<bash-stdout>nothing to commit</bash-stdout><bash-stderr></bash-stderr>",
    ]

    files.play(NEXT_PROMPT)
    assert _turns(files) == (TWO_TURNS, TWO_TURNS)
