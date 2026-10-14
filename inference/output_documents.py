# Copyright (c) 2026 Zhambyl Yermagambet
"""Declare accepted documents from inference command output."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

PERMISSIVE_MODEL_CONFIG = ConfigDict(extra="allow")
CODEX_ANSWER_ITEM_TYPE = "agent_message"


class CodexItem(BaseModel):
    """Hold the text of one Codex output item."""

    model_config = PERMISSIVE_MODEL_CONFIG
    item_type: str | None = Field(default=None, alias="type")
    text: str | None = None


class CodexEvent(BaseModel):
    """Hold one Codex output event."""

    model_config = PERMISSIVE_MODEL_CONFIG
    event_item: CodexItem | None = Field(default=None, alias="item")


class StructuredAnswer(BaseModel):
    """Hold a structured answer: a JSON object of the requested schema."""

    model_config = PERMISSIVE_MODEL_CONFIG


class ClaudeOutput(BaseModel):
    """Hold the structured and plain forms of Claude output."""

    model_config = PERMISSIVE_MODEL_CONFIG
    is_error: bool = False
    structured_output: StructuredAnswer | None = None
    result: str | None = None
