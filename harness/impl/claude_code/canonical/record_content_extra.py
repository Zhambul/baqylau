# Copyright (c) 2026 Zhambyl Yermagambet
"""Record content extra."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from harness.impl.claude_code.canonical.record_common import FOREIGN, ForeignMetadata
from harness.impl.claude_code.canonical.record_content_blocks import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from harness.impl.claude_code.ids import ClaudeCodeCallId


class FallbackBlock(BaseModel):
    """Represent fallback block.

    A model-swap notice Claude Code injects into `message.content` itself
        (corpus: `{"type": "fallback", "from": "...", "to": "..."}`) — nothing
        here reads it, declared so its shape does not silently drift unnoticed.
        `from` is aliased: it is a Python keyword.
    """

    model_config = FOREIGN
    type: Literal["fallback"] = "fallback"
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None


class ServerToolUseBlock(BaseModel):
    """Represent a tool call that the model server runs itself.

    Claude Code 2.1.296 writes the advisor call in this shape (corpus:
        `{"type": "server_tool_use", "name": "advisor", "input": {}}`). The
        server runs the tool, so no local tool result follows. Nothing reads it.
    """

    model_config = FOREIGN
    type: Literal["server_tool_use"] = "server_tool_use"
    id: str | None = None
    name: str | None = None
    input: ForeignMetadata | None = None


class AdvisorToolResultBlock(BaseModel):
    """Represent the reply of the advisor to a server tool call.

    Corpus: the content is `{"type": "advisor_redacted_result",
        "encrypted_content": "..."}`, so it has no readable text. Nothing reads it.
    """

    model_config = FOREIGN
    type: Literal["advisor_tool_result"] = "advisor_tool_result"
    tool_use_id: ClaudeCodeCallId | None = None
    content: ForeignMetadata | None = None


MessageContentBlock = Annotated[
    TextBlock
    | ToolUseBlock
    | ToolResultBlock
    | ThinkingBlock
    | ImageBlock
    | FallbackBlock
    | ServerToolUseBlock
    | AdvisorToolResultBlock,
    Field(discriminator="type"),
]
