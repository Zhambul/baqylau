# Copyright (c) 2026 Zhambyl Yermagambet
"""Install only the Claude Code hook events that baqylau reads."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from harness.impl.claude_code import install, settings_models
from harness.impl.claude_code.hooks.constants import HookEvent

if TYPE_CHECKING:
    from pathlib import Path

COMMAND_FIELD = "command"
HOOKS_FIELD = "hooks"
STATUS_LINE_FIELD = "statusLine"
TEXT_ENCODING = "utf-8"
OLD_HOOK_COMMAND = "/old/venv/bin/python /old/baqylau/client/claude_hook.py"
OTHER_TOOL_COMMAND = "/bin/sh /home/.orca/agent-hooks/claude-hook.sh"
# Another tool can use the same file name as the baqylau hook client.
SAME_NAME_COMMAND = "python3 /opt/othertool/hooks/claude_hook.py"
# An install from before the hook set put the hook on every event.
UNREAD_EVENTS = ("PostToolBatch", "MessageDisplay", "Notification", "TeammateIdle")
HUD_COMMAND = "bash -c 'exec bun \"$HOME/hud/index.ts\" --extra-cmd \"python3 adapter.py\"'"
OLD_STATUS_LINE = f"/old/venv/bin/python /old/baqylau/client/claude_statusline.py {HUD_COMMAND}"


def _other_tool_group(command: str = OTHER_TOOL_COMMAND, **group_fields: str) -> dict[str, object]:
    return {**group_fields, HOOKS_FIELD: [{"type": COMMAND_FIELD, COMMAND_FIELD: command, "timeout": 10}]}


def _installed(tmp_path: Path) -> Path:
    old_group = {HOOKS_FIELD: [{"type": COMMAND_FIELD, COMMAND_FIELD: OLD_HOOK_COMMAND}]}
    hooks: dict[str, list[object]] = {event: [old_group] for event in (*HookEvent, *UNREAD_EVENTS)}
    hooks["PreToolUse"].append(_other_tool_group(matcher="*"))
    hooks["TeammateIdle"].append(_other_tool_group())
    hooks["Notification"].append(_other_tool_group(SAME_NAME_COMMAND))
    hooks["Stop"].append(_other_tool_group(SAME_NAME_COMMAND))
    status_line = {"type": COMMAND_FIELD, COMMAND_FIELD: OLD_STATUS_LINE, "padding": 0}
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"model": "fable", HOOKS_FIELD: hooks, STATUS_LINE_FIELD: status_line}),
        encoding=TEXT_ENCODING,
    )
    install.install(path)
    return path


def _own_events(path: Path) -> list[str]:
    """Name each event one time for each group that runs the installed hook command.

    Returns:
        The event names, with one name for each such group.

    """
    hooks = settings_models.read_settings(path).hooks
    own_command = install.hook_command()
    return [
        event
        for event, hook_groups in hooks.items()
        for hook_group in hook_groups
        if own_command in [hook_handler.command for hook_handler in hook_group.hooks]
    ]


def test_installer_hooks_only_the_read_events(tmp_path: Path) -> None:
    """Each read event gets the hook one time, and each other event loses it."""
    path = _installed(tmp_path)

    assert sorted(_own_events(path)) == sorted(HookEvent)
    assert OLD_HOOK_COMMAND not in path.read_text(encoding=TEXT_ENCODING)
    assert "PostToolBatch" not in settings_models.read_settings(path).hooks


def test_installer_keeps_hooks_of_other_tools(tmp_path: Path) -> None:
    """The groups of other tools and the other keys of the person stay as they were.

    Only a hook client in a baqylau `client` folder is a baqylau hook.
    """
    document = json.loads(_installed(tmp_path).read_text(encoding=TEXT_ENCODING))

    assert document[HOOKS_FIELD]["PreToolUse"][0] == _other_tool_group(matcher="*")
    assert document[HOOKS_FIELD]["TeammateIdle"] == [_other_tool_group()]
    assert document[HOOKS_FIELD]["Notification"] == [_other_tool_group(SAME_NAME_COMMAND)]
    assert document[HOOKS_FIELD]["Stop"][0] == _other_tool_group(SAME_NAME_COMMAND)
    assert document["model"] == "fable"


def test_installer_runs_the_status_line_directly(tmp_path: Path) -> None:
    """The status line runs the command that the shim ran, with the same text."""
    status_line = json.loads(_installed(tmp_path).read_text(encoding=TEXT_ENCODING))[STATUS_LINE_FIELD]

    assert status_line[COMMAND_FIELD] == HUD_COMMAND
    assert status_line["padding"] == 0


def test_second_install_changes_nothing(tmp_path: Path) -> None:
    """Verify that the installer can run again after each update."""
    path = _installed(tmp_path)
    first = path.read_text(encoding=TEXT_ENCODING)

    install.install(path)

    assert path.read_text(encoding=TEXT_ENCODING) == first
