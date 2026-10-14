# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a question that Codex asks while its turn continues."""

from __future__ import annotations

from harness.impl.codex.canonical import record_task_records, record_terminal_records, record_tool_requests
from harness.impl.codex.canonical.vocabulary import empty_record


def async_question_record(arguments: str | None) -> record_terminal_records.RolloutRecord:
    """Show a `request_user_input_async` question as a message of the agent.

    The user answers it in a later prompt, not in a dialog, and the turn
    continues. So the question is a message with its options, and no
    question waits for an answer.

    Returns:
        The message record, or an empty record when the call has no question.

    """
    ask_arguments = record_tool_requests.AsyncAskArguments.model_validate_json(arguments or "{}")
    text = "\n\n".join(_question_text(question) for question in ask_arguments.questions or ())
    return record_task_records.MessageRecord(text=text, phase="") if text else empty_record()


def _question_text(question: record_tool_requests.AsyncAskQuestion) -> str:
    options = "\n".join(f"- {option}" for option in question.options or ())
    return f"{question.title}\n\n{options}" if options else question.title
