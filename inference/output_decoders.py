# Copyright (c) 2026 Zhambyl Yermagambet
"""Decode the answers in provider-specific output documents."""

from __future__ import annotations

from pydantic import BaseModel, ValidationError

from inference.output_documents import CODEX_ANSWER_ITEM_TYPE, ClaudeOutput, CodexEvent


def provider_answers(document_text: str) -> tuple[str, ...]:
    """Read the answers in one Codex event or one Claude result.

    Returns:
        The answer texts, the structured answer first.

    """
    event = _document(CodexEvent, document_text)
    if event is not None and event.event_item is not None:
        message = event.event_item
        return (message.text,) if message.item_type == CODEX_ANSWER_ITEM_TYPE and message.text else ()
    output = _document(ClaudeOutput, document_text)
    if output is None or output.is_error:
        return ()
    answers: list[str] = []
    if output.structured_output is not None:
        answers.append(output.structured_output.model_dump_json())
    if output.result:
        answers.append(output.result)
    return tuple(answers)


def _document[Document: BaseModel](
    document_type: type[Document],
    document_text: str,
) -> Document | None:
    try:
        return document_type.model_validate_json(document_text)
    except ValidationError:
        return None
