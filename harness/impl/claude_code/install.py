# Copyright (c) 2026 Zhambyl Yermagambet
"""Install the baqylau hooks in the Claude Code settings.

    .venv/bin/python -m harness.impl.claude_code.install

Run it again after an update. Claude Code starts one process for each hook, so
each event in `HookEvent` gets one baqylau hook, and each other event loses
it. The hooks of other tools stay as they are. A status line that runs through
the old status-line shim runs its own command directly, because the shim only
starts that command.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from core import clients
from harness.impl.claude_code.hooks.constants import HookEvent
from harness.impl.claude_code.settings_models import (
    HookGroup,
    HookHandler,
    StatusLine,
    read_settings,
    write_settings,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from harness.impl.claude_code.settings_models import HookGroups

HOOK_CLIENT = "claude_hook.py"
STATUS_LINE_SHIM = "claude_statusline.py"
# The hook client reads only the standard library, and each hook starts a new
# interpreter: -S does not import `site`, and -I does not read the environment.
INTERPRETER_FLAGS = ("-I", "-S")
CONFIGURATION_VARIABLE = "CLAUDE_CONFIG_DIR"
SETTINGS_FILE = "settings.json"


class EventHooks(NamedTuple):
    """The hook groups of one event."""

    event: str
    groups: HookGroups


def hook_command() -> str:
    """Return the command that runs the hook client.

    Returns:
        The shell command for one hook handler.

    """
    return shlex.join((sys.executable, *INTERPRETER_FLAGS, clients.path(HOOK_CLIENT)))


def installed_hooks(
    hooks: Mapping[str, HookGroups],
    command: str,
) -> Iterator[EventHooks]:
    """Put the hook command on each event in `HookEvent`, and on no other event.

    An event keeps the groups of other tools. A group that holds only a
    baqylau command goes away with that command.

    Yields:
        Each event that has a group, with its groups.

    """
    own_handler = HookHandler(type="command", command=command)
    own_group = HookGroup(hooks=(own_handler,))
    for event in (*hooks, *sorted(set(HookEvent).difference(hooks))):
        kept = (_without_own_hook(hook_group) for hook_group in hooks.get(event, ()))
        groups = tuple(hook_group for hook_group in kept if hook_group.hooks)
        if event in HookEvent:
            groups = (*groups, own_group)
        if groups:
            yield EventHooks(event, groups)


def direct_status_line(status_line: StatusLine) -> StatusLine:
    """Run the configured status line command without the old shim.

    Returns:
        The status line with the command that the shim ran, or the same status line.

    """
    try:
        words = shlex.split(status_line.command)
    except ValueError:
        return status_line
    names = [Path(word).name for word in words]
    if STATUS_LINE_SHIM not in names[:-1]:
        return status_line
    shim = names.index(STATUS_LINE_SHIM)
    direct = status_line.model_copy()
    direct.command = shlex.join(words[shim + 1:])
    return direct


def install(settings_path: Path) -> None:
    """Install the hooks and the direct status line in one settings file."""
    settings = read_settings(settings_path)
    settings.hooks = dict(installed_hooks(settings.hooks, hook_command()))
    if settings.status_line is not None:
        settings.status_line = direct_status_line(settings.status_line)
    write_settings(settings_path, settings)


def _without_own_hook(hook_group: HookGroup) -> HookGroup:
    # The client path is the last word of a baqylau command, maybe in quotes.
    kept = hook_group.model_copy()
    kept.hooks = tuple(
        hook_handler
        for hook_handler in hook_group.hooks
        if Path(hook_handler.command.rstrip("'\" ")).name != HOOK_CLIENT
    )
    return kept


def main() -> None:
    """Install the hooks in the settings of the configured Claude Code."""
    configuration = os.environ.get(CONFIGURATION_VARIABLE)
    install(Path(configuration or Path.home() / ".claude") / SETTINGS_FILE)


if __name__ == "__main__":
    main()
