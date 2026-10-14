# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex question that does not stop the turn."""

from domain.content import content_text
from domain.entry_conversation import MessageBody
from domain.ids import SessionId
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")


# Harness limit: codex only. Only Codex asks the user a question and continues its turn.
def test_async_question_is_shown() -> None:
    """Show a question that Codex asks while it continues to work.

    The user answers in the next prompt, not in a dialog. So the question is
    a message of the agent, with its options.
    """
    application = replay("audit_codex_async_question.jsonl", CODEX_HARNESS, "rollout")

    entries = application.session_data.entries_page(SESSION, limit=100).entries
    messages = [entry.body for entry in entries if isinstance(entry.body, MessageBody)]
    assert [content_text(message.content) for message in messages] == [
        "Which dashboard behavior do you want?\n\n- Show plans (Recommended)\n- Add an approval step",
    ]
