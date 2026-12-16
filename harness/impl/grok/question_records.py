# Copyright (c) 2026 Zhambyl Yermagambet
"""Read native question choices and dashboard answers."""

from pydantic import AliasChoices, BaseModel, Field


class Option(BaseModel):
    """Read a native option."""

    id: str
    label: str
    description: str | None = None


class Question(BaseModel):
    """Read the native question text."""

    id: str
    prompt: str
    options: tuple[Option, ...] = ()
    multiple: bool = Field(
        default=False, validation_alias=AliasChoices("allowMultiple", "allow_multiple", "multiple", "multiSelect"),
    )


class Selection(BaseModel):
    """Read the chosen option identifiers."""

    question: str = Field(alias="questionId")
    selected: tuple[str, ...] = Field((), alias="selectedOptionIds")
    text: str | None = Field(None, validation_alias=AliasChoices("freeformText", "text", "other"))


class Answer(BaseModel):
    """Read the common dashboard answer format."""

    selected: tuple[str, ...] = ()
    other: str | None = None
