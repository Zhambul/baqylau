# Copyright (c) 2026 Zhambyl Yermagambet
"""Ask a model for a session title, and read the title from its answer."""

from __future__ import annotations

import re

from pydantic import BaseModel, TypeAdapter, ValidationError

from inference.contract import AnswerFormat
from naming.errors import EmptyModelTitleError, ShortModelTitleError
from naming.titles import normalize_title

TITLE_SCHEMA_JSON = (
    '{"type":"object","properties":{"title":{"type":"string"}},"required":["title"],"additionalProperties":false}'
)
# A model can put the JSON object in a Markdown fence or in other text.
TITLE_FIELD = re.compile(r'"title"\s*:\s*"((?:\\.|[^"\\])*)"')


class TitleDocument(BaseModel):
    """Hold a structured model title."""

    title: str


def title_answer(answer: str) -> str | None:
    """Read the title from one model answer, and normalize it.

    The check uses the normalized title, because the normalization removes
    tags, marks, and all lines after the first. A title that becomes too short
    is a wrong answer, so the provider tries again.

    Returns:
        The normalized title, or None when the answer has no title of the requested shape.

    """
    title = _document_title(answer) or _field_title(answer)
    if title is None:
        return None
    try:
        return normalize_title(title)
    except (EmptyModelTitleError, ShortModelTitleError):
        return None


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
