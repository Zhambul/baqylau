# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Codex batches whose commands cannot be read from the script alone."""

from domain.content import content_text
from domain.entries import SessionEntry
from domain.entry_base import RunState
from domain.entry_shells import ShellFinishedBody, ShellStartedBody
from domain.ids import SessionId
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")


# Harness limit: codex only. Only Codex starts commands from a JavaScript batch.
def test_failed_script_finishes_its_commands() -> None:
    """Finish a command that a failed script did not run.

    The patch fails first, so the script stops before the command. Codex
    writes no native completion for a command that did not run, and the
    command must not stay open.
    """
    entries = _entries("audit_codex_failed_batch_script.jsonl")

    assert _commands(entries) == ["make check"]
    assert _finished_states(entries) == [RunState.FAILED]


# Harness limit: codex only. Only Codex starts commands from a JavaScript batch.
def test_built_command_waits_for_its_native_item() -> None:
    """Show the command that ran when the script builds it from parts.

    A command built with `+` is not the first string of the script. The
    native completion gives the command, and the other command of the batch
    keeps its own completion.
    """
    entries = _entries("audit_codex_built_command.jsonl")

    assert sorted(_commands(entries)) == ["ls", "python3 -m venv /tmp/codex-batch-test/venv"]
    assert _finished_states(entries) == [RunState.SUCCEEDED, RunState.SUCCEEDED]


def _entries(filename: str) -> tuple[SessionEntry, ...]:
    application = replay(filename, CODEX_HARNESS, "rollout")
    return application.session_data.entries_page(SESSION, limit=100).entries


def _commands(entries: tuple[SessionEntry, ...]) -> list[str]:
    return [content_text(entry.body.command) for entry in entries if isinstance(entry.body, ShellStartedBody)]


def _finished_states(entries: tuple[SessionEntry, ...]) -> list[RunState]:
    return [entry.body.state for entry in entries if isinstance(entry.body, ShellFinishedBody)]
