# Copyright (c) 2026 Zhambyl Yermagambet
"""Define stable values for Claude Code hooks."""

from enum import StrEnum

from domain.ids import HarnessName

HARNESS = HarnessName("claude_code")
CLI_PROCESS_NAME = "claude"
CHROME_TOOL_PREFIX = "mcp__claude-in-chrome__"


class HookEvent(StrEnum):
    """A Claude Code hook event that baqylau reads.

    Each delivery of one of these events gives a fact or a reply. Claude Code
    starts one process for each hook, so `install.py` installs only these
    events, and the gateway records nothing for a different event. The other
    events give no fact (for example PostToolBatch, MessageDisplay and
    Notification), or the transcript gives their fact (TeammateIdle,
    PostCompact).
    """

    # These two start the session. When the daemon did not get the
    # SessionStart, the first prompt starts the session.
    SESSION_START = "SessionStart"
    USER_PROMPT_SUBMIT = "UserPromptSubmit"
    SESSION_END = "SessionEnd"
    # These start and finish a tool call. PreToolUse also sends the output of
    # a command to a file.
    PRE_TOOL_USE = "PreToolUse"
    POST_TOOL_USE = "PostToolUse"
    POST_TOOL_USE_FAILURE = "PostToolUseFailure"
    # This approves a Chrome request.
    PERMISSION_REQUEST = "PermissionRequest"
    STOP = "Stop"
    STOP_FAILURE = "StopFailure"
    SUBAGENT_START = "SubagentStart"
    SUBAGENT_STOP = "SubagentStop"
    TASK_CREATED = "TaskCreated"
    TASK_COMPLETED = "TaskCompleted"
    PRE_COMPACT = "PreCompact"
