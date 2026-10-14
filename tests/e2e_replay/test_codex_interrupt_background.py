# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex interrupt while a command runs in the background."""

from domain.entry_base import RunState
from domain.entry_shells import ShellFinishedBody
from domain.ids import SessionId
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")


# Harness limit: codex only. Only Codex keeps a yielded command running after an interrupt.
def test_interrupt_keeps_background_command() -> None:
    """Keep a background command open when the user interrupts its turn.

    Codex does not stop a yielded process at an interrupt. The next turn
    stops it, and its native completion gives the real result.
    """
    application = replay("audit_codex_interrupt_background.jsonl", CODEX_HARNESS, "rollout")

    entries = application.session_data.entries_page(SESSION, limit=100).entries
    finishes = [entry.body for entry in entries if isinstance(entry.body, ShellFinishedBody)]
    assert [finish.state for finish in finishes] == [RunState.SUCCEEDED]
    assert [finish.exit_code for finish in finishes] == [0]
