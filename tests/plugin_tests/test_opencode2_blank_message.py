# Copyright (c) 2026 Zhambyl Yermagambet
"""Make no message fact from an OpenCode2 step that ends with only white space."""

from pathlib import Path

from domain.content import TextContent
from domain.event_conversation import MessageCreated
from harness.impl.opencode2 import conversation
from harness.impl.opencode2.records import NativeRecord

# A real step end: after an application restart, a subagent ended its step
# with one line break and two output tokens.
BLANK_MESSAGE_RECORD = Path(__file__).parents[1] / "e2e/fixtures/audit_opencode2_blank_message.jsonl"


def test_blank_step_message_makes_no_fact() -> None:
    """Make no message fact from a step message that is only white space.

    The feed refuses an empty message entry, and the reaction loop records it as an error.
    """
    record = NativeRecord.model_validate_json(BLANK_MESSAGE_RECORD.read_text())

    assert conversation.payloads(record) == ()


def test_step_message_with_text_makes_a_fact() -> None:
    """Keep the message of a step that ends with text."""
    blank = NativeRecord.model_validate_json(BLANK_MESSAGE_RECORD.read_text())
    record = blank.model_copy(update={"message": "RESTART_WORK_DONE"})

    messages = conversation.payloads(record)
    message_contents = [message.content for message in messages if isinstance(message, MessageCreated)]

    assert [type(message) for message in messages] == [MessageCreated]
    assert message_contents == [TextContent("RESTART_WORK_DONE")]
