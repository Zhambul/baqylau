# Copyright (c) 2026 Zhambyl Yermagambet
"""Show why a native execution failed."""

from domain import event_conversation, ids, messaging
from domain.content import TextContent
from domain.event_base import EventPayload
from harness.impl.opencode2.records import NativeRecord


def payloads(native_record: NativeRecord) -> tuple[EventPayload, ...]:
    """Read the error that failed a turn.

    The error text goes to a system message before the finish, so the feed
    shows why the turn failed.

    Returns:
        The error message, when the error has text.

    """
    error = native_record.event.details.error
    if error is None or not error.message:
        return ()
    event_id = native_record.event.id
    return (event_conversation.MessageCreated(
        ids.MessageId(f"{event_id}:error"),
        messaging.MessageRole.SYSTEM,
        TextContent(error.message),
        messaging.MessagePhase.SYNTHETIC,
        None,
    ),)
