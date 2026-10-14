# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex process id that a later command gets again."""

from domain.entries import EntryTypeName
from domain.ids import SessionId
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")
# The earlier command and the new command.
COMMAND_COUNT = 2


# Harness limit: codex only. Only Codex reports a native process id for each command.
def test_reused_process_finishes_new_command() -> None:
    """Finish the new command when its process id was the id of an earlier command.

    The operating system gives process ids again. The earlier command is
    finished, so the completion is for the open command with the same text.
    """
    application = replay("audit_codex_reused_process.jsonl", CODEX_HARNESS, "rollout")

    entries = application.session_data.entries_page(SESSION, limit=100).entries
    finished = [entry for entry in entries if entry.entry_type == EntryTypeName.SHELL_FINISHED]
    assert len(finished) == COMMAND_COUNT
