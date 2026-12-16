# Copyright (c) 2026 Zhambyl Yermagambet
"""Own item registry models."""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field

from harness.impl.codex.canonical import (
    record_collaboration_items as collaboration_items,
    record_file_items as file_items,
    record_mcp_items as mcp_items,
    record_web_items as web_items,
)
from harness.impl.codex.canonical.record_config import FOREIGN, OPEN_FOREIGN
from harness.impl.codex.ids_conversation_types import CodexTurnId
from harness.impl.codex.ids_session_types import CodexSessionId

if TYPE_CHECKING:
    from collections.abc import Mapping

type ItemCompletedItem = (
    file_items.FileChangeItem
    | file_items.CommandExecutionItem
    | collaboration_items.SubAgentActivityItem
    | collaboration_items.CollabAgentToolCallItem
    | collaboration_items.PlanItem
    | mcp_items.McpToolCallItem
    | web_items.WebActionItem
    | mcp_items.CoveredItem
)


class ItemCompletedType(StrEnum):
    """Represent item completed type."""

    FILE_CHANGE = "FileChange"
    COMMAND_EXECUTION = "CommandExecution"
    SUBAGENT_ACTIVITY = "SubAgentActivity"
    COLLAB_AGENT_TOOL_CALL = "CollabAgentToolCall"
    PLAN = "Plan"
    USER_MESSAGE = "UserMessage"
    AGENT_MESSAGE = "AgentMessage"
    REASONING = "Reasoning"
    MCP_TOOL_CALL = "McpToolCall"
    CONTEXT_COMPACTION = "ContextCompaction"
    EXTENSION = "Extension"
    IMAGE_VIEW = "ImageView"
    WEB_SEARCH = "WebSearch"


ITEM_COMPLETED_ITEMS: Mapping[ItemCompletedType, type[ItemCompletedItem]] = MappingProxyType({
    ItemCompletedType.FILE_CHANGE: file_items.FileChangeItem,
    ItemCompletedType.COMMAND_EXECUTION: file_items.CommandExecutionItem,
    ItemCompletedType.SUBAGENT_ACTIVITY: collaboration_items.SubAgentActivityItem,
    ItemCompletedType.COLLAB_AGENT_TOOL_CALL: collaboration_items.CollabAgentToolCallItem,
    ItemCompletedType.PLAN: collaboration_items.PlanItem,
    ItemCompletedType.USER_MESSAGE: mcp_items.CoveredItem,
    ItemCompletedType.AGENT_MESSAGE: mcp_items.CoveredItem,
    ItemCompletedType.REASONING: mcp_items.CoveredItem,
    ItemCompletedType.MCP_TOOL_CALL: mcp_items.McpToolCallItem,
    ItemCompletedType.CONTEXT_COMPACTION: mcp_items.CoveredItem,
    ItemCompletedType.EXTENSION: web_items.WebActionItem,
    ItemCompletedType.IMAGE_VIEW: mcp_items.CoveredItem,
    ItemCompletedType.WEB_SEARCH: web_items.WebActionItem,
})


CompletedItem = Annotated[
    file_items.FileChangeItem
    | file_items.CommandExecutionItem
    | collaboration_items.SubAgentActivityItem
    | collaboration_items.CollabAgentToolCallItem
    | collaboration_items.PlanItem
    | mcp_items.McpToolCallItem
    | web_items.WebActionItem
    | mcp_items.CoveredItem,
    Field(discriminator="type"),
]


class ItemCompletedPayload(BaseModel):
    """Represent item completed payload."""

    model_config = FOREIGN
    content_token_count: int | None = None
    type: Literal["item_completed"] = "item_completed"
    turn_id: CodexTurnId | None = None
    started_at_ms: int | None = None
    completed_at_ms: int | None = None
    thread_id: CodexSessionId | None = None
    completed_item: CompletedItem | None = Field(default=None, alias="item")


class ItemTypeHeader(BaseModel):
    """Represent item type header."""

    model_config = OPEN_FOREIGN
    type: str | None = None
