# Copyright (c) 2026 Zhambyl Yermagambet
"""Select the first semantic user prompt from session data."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeGuard

from domain.content import TextContent, content_text
from domain.entry_conversation import MessageBody
from naming.errors import MissingSessionPromptError

if TYPE_CHECKING:
    from domain.entry_base import EntryBody
    from domain.event_conversation import MessageCreated
    from harness.models.session import (
        Session,
    )
    from repository.contract.session_data import SessionDataRepository


def first_user_prompt(
    session: Session,
    session_data_repository: SessionDataRepository,
) -> str:
    """Return the first semantic user prompt in a session.

    Returns:
        First semantic user prompt in a session.

    Raises:
        MissingSessionPromptError: If a session prompt is absent.

    """
    entries = session_data_repository.entries_of_types(
        session.session_id,
        ("message",),
    )
    for entry in entries:
        if _is_user_prompt(entry.body):
            return content_text(entry.body.content)
    raise MissingSessionPromptError


def _is_user_prompt(body: EntryBody) -> TypeGuard[MessageBody]:
    return isinstance(body, MessageBody) and body.role == "user" and body.phase == "prompt"


def is_answer(message: MessageCreated | MessageBody) -> bool:
    """Return whether the agent sent a complete text answer to the user.

    Returns:
        True for a nonempty final answer.

    """
    return (
        message.role == "assistant"
        and message.phase == "end_turn"
        and message.recipient_actor_id is None
        and isinstance(message.content, TextContent)
        and bool(message.content.text.strip())
    )


def first_exchange(session: Session, session_data_repository: SessionDataRepository) -> tuple[str, str]:
    """Read only the first prompt and answer of the lead agent for the title.

    Returns:
        The user request and the first complete answer, in that order.

    Raises:
        MissingSessionPromptError: If the feed has no complete exchange.

    """
    prompt = ""
    for entry in session_data_repository.entries_of_types(session.session_id, ("message",)):
        body = entry.body
        if entry.actor_id != session.lead_actor_id or not isinstance(body, MessageBody):
            continue
        if not prompt and _is_user_prompt(body):
            prompt = content_text(body.content).strip()
        elif prompt and is_answer(body):
            return prompt, content_text(body.content)
    raise MissingSessionPromptError
