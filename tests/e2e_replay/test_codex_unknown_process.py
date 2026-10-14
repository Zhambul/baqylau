# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex batch that sends input to a process that baqylau cannot find."""

from domain.entries import EntryTypeName
from domain.ids import SessionId
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")
# The open command of the first batch and the command of the second batch.
COMMAND_COUNT = 2


# Harness limit: codex only. Only Codex starts commands from a JavaScript batch.
def test_unknown_process_keeps_the_other_commands() -> None:
    """Show the commands of a batch when one input goes to an unknown process.

    An earlier cell printed the process id in a shape that baqylau does not
    read, so the input cannot find its command. The other command of the same
    batch must still show.
    """
    application = replay("audit_codex_unknown_process_batch.jsonl", CODEX_HARNESS, "rollout")

    entries = application.session_data.entries_page(SESSION, limit=100).entries
    started = [entry for entry in entries if entry.entry_type == EntryTypeName.SHELL_STARTED]
    assert len(started) == COMMAND_COUNT
    assert "printf ready" in str(started[-1].body)
