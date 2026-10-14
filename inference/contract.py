# Copyright (c) 2026 Zhambyl Yermagambet
"""The application-wide inference contract, independent of any harness."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AnswerFormat:
    """Name the JSON form that the answer to a prompt must have.

    The provider must answer with a JSON document of the schema. The read
    function gives the answer from one document, or None for a document of a
    wrong form. Then the provider tries again.
    """

    schema_json: str
    read: Callable[[str], str | None]


@dataclass(frozen=True)
class ModelPromptRequest:
    """Hold one prompt and its audit session identifier.

    A request with no answer format gets the plain answer of the model.
    """

    prompt: str
    session_id: str = ""
    answer_format: AnswerFormat | None = None


@dataclass(frozen=True)
class ModelPromptResponse:
    """Hold the text returned by one model request."""

    text: str


class Model(Protocol):
    """Send one prompt to a model."""

    def send(self, model_prompt_request: ModelPromptRequest) -> ModelPromptResponse:
        """Send one prompt and return its text response."""
        ...


class ModelFactory(Protocol):
    """Provide models by application size class."""

    def big(self) -> Model:
        """Return the configured large model."""
        ...

    def mid(self) -> Model:
        """Return the configured middle model."""
        ...

    def small(self) -> Model:
        """Return the configured small model."""
        ...
