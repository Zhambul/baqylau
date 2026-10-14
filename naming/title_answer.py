# Copyright (c) 2026 Zhambyl Yermagambet
"""Ask a model for a session title, and read the title from its answer."""

from __future__ import annotations

import re

from pydantic import BaseModel, TypeAdapter, ValidationError

from inference.contract import AnswerFormat
from naming.titles import MINIMUM_TITLE_WORDS

TITLE_SCHEMA_JSON = (
    '{"type":"object","properties":{"title":{"type":"string"}},"required":["title"],"additionalProperties":false}'
)
# A model can put the JSON object in a Markdown fence or in other text.
TITLE_FIELD = re.compile(r'"title"\s*:\s*"((?:\\.|[^"\\])*)"')


class TitleDocument(BaseModel):
    """Hold a structured model title."""

    title: str


def title_answer(answer: str) -> str | None:
    """Read the title from one model answer.

    Returns:
        The title, or None when the answer has no title of the requested shape.

    """
    title = _document_title(answer) or _field_title(answer)
    if title is None or len(title.split()) < MINIMUM_TITLE_WORDS:
        return None
    return title


def _document_title(answer: str) -> str | None:
    try:
        return TitleDocument.model_validate_json(answer).title
    except ValidationError:
        return None


def _field_title(answer: str) -> str | None:
    match = TITLE_FIELD.search(answer)
    if match is None:
        return None
    try:
        return TypeAdapter(str).validate_json(f'"{match.group(1)}"')
    except ValidationError:
        return None


TITLE_FORMAT = AnswerFormat(TITLE_SCHEMA_JSON, title_answer)
