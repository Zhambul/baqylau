# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the part of a model request that its cache key keeps: the conversation and the request settings.

Claude Code tells the model about its environment in system messages and in one
reminder: the paths and the system, the deferred tools, the agent types, the
skills, and the Git state at the start. They change with the order in which the
MCP servers and the plug-ins of the person start, and the Git state shows the
files that earlier scenarios of the worker left. The key leaves out only these
parts. Each other part stays in the key, for example the result of a subagent
in a reminder, so a new text of a new harness version gives only misses.
"""

from __future__ import annotations

import json
import re

ENVIRONMENT_STARTS = (
    "# Environment",
    "The following deferred tools",
    "Available agent types",
    "The following skills are available",
    "As you answer the user's questions, you can use the following context:",
)
ENVIRONMENT_TEXT = "|".join(map(re.escape, ENVIRONMENT_STARTS))
ENVIRONMENT_REMINDER = re.compile(rf"<system-reminder>\s*(?:{ENVIRONMENT_TEXT}).*?</system-reminder>\s*", re.DOTALL)
# The day of the run, and the time that a subagent took.
UNKEYED_VALUE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|(?<=<duration_ms>)\d+(?=</duration_ms>)")
UNKEYED_VALUE_PLACE = "<VALUE>"
# The system prompt and the tool descriptions change from run to run, and
# `metadata` has the session of the run. The names of the tools stay in the key.
UNKEYED_FIELDS = frozenset(("system", "tools", "metadata", "messages"))
UNKEYED_PARTS = frozenset(("cache_control", "signature"))
# A tool of an MCP server is there only when its server started in time.
MCP_TOOL_PREFIX = "mcp__"
SYSTEM_ROLE = "system"
TEXT = "text"


def keyed_text(request: dict[str, object]) -> str:
    """Write the part of a request that the key keeps.

    Returns:
        The kept part as JSON text with sorted fields.

    """
    keyed = {name: field for name, field in request.items() if name not in UNKEYED_FIELDS}
    keyed["messages"] = _without_noise(request.get("messages"))
    keyed["tools"] = _tool_names(request.get("tools"))
    return UNKEYED_VALUE.sub(UNKEYED_VALUE_PLACE, json.dumps(keyed, sort_keys=True))


def _tool_names(tools: object) -> list[str]:
    if not isinstance(tools, list):
        return []
    described = [tool for tool in tools if isinstance(tool, dict)]
    names = [str(tool.get("name")) for tool in described]
    return sorted(name for name in names if not name.startswith(MCP_TOOL_PREFIX))


def _without_noise(part: object) -> object:
    if isinstance(part, str):
        return ENVIRONMENT_REMINDER.sub("", part).strip()
    if isinstance(part, list):
        cleaned = [_without_noise(element) for element in part]
        return [element for element in cleaned if not _noise(element)]
    if isinstance(part, dict):
        kept = {name: field for name, field in part.items() if name not in UNKEYED_PARTS}
        return {name: _without_noise(field) for name, field in kept.items()}
    return part


def _noise(part: object) -> bool:
    """Tell whether a part is an empty text, or a system message about the environment.

    Returns:
        True for a part that the key leaves out.

    """
    if not isinstance(part, dict):
        return False
    if part.get("role") == SYSTEM_ROLE:
        return _environment_text(part.get("content"))
    return part.get("type") == TEXT and not part.get(TEXT)


def _environment_text(message_content: object) -> bool:
    blocks = message_content if isinstance(message_content, list) else [{TEXT: message_content}]
    described = [block for block in blocks if isinstance(block, dict)]
    texts = [str(block.get(TEXT)) for block in described]
    return bool(texts) and texts[0].startswith(ENVIRONMENT_STARTS)
