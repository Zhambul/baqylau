# Copyright (c) 2026 Zhambyl Yermagambet
"""Check which tool inputs the OpenCode reader reads."""

import pytest
from pydantic import ValidationError

from harness.impl.opencode2.tool_records import SHELL_TOOL, NativeTool


def test_changed_known_tool_input_is_refused() -> None:
    """Refuse a changed input shape of a native tool that Baqylau reads, so the change stays visible."""
    with pytest.raises(ValidationError):
        NativeTool.model_validate({"name": SHELL_TOOL, "input": {"command": ["ls"]}})


def test_foreign_tool_input_is_not_read() -> None:
    """Accept the input of another tool, for example an MCP tool, and read nothing from it."""
    tool = NativeTool.model_validate({"name": "mcp_search", "input": {"id": 8863, "command": "ls"}})

    assert tool.input is None
