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

import io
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
# The hook client of each baqylau folder has a path that ends with these
# parts. A hook of another tool can use the same file name in a different folder.
OWN_HOOK_PATH = Path(clients.path(HOOK_CLIENT)).parts[-2:]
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

    Claude Code gives the command to a shell. Only the interpreter and the shim
    go away. The text after the shim stays exactly as it is, so that the shell
    expands `~`, `$HOME` and redirections as it did before.

    Returns:
        The status line with the command that the shim ran, or the same status line.

    """
    text = io.StringIO(status_line.command)
    words = shlex.shlex(text, posix=True)
    words.whitespace_split = True
    try:
        for word in words:
            if Path(word).name == STATUS_LINE_SHIM:
                break
    except ValueError:
        return status_line
    # The lexer reads one character at a time, so the text that it did not read
    # is the text after the shim. With no shim, it read all the text.
    own_command = text.read().lstrip()
    if not own_command:
        return status_line
    direct = status_line.model_copy()
    direct.command = own_command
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
        if Path(hook_handler.command.rstrip("'\" ")).parts[-2:] != OWN_HOOK_PATH
    )
    return kept


def main() -> None:
    """Install the hooks in the settings of the configured Claude Code."""
    configuration = os.environ.get(CONFIGURATION_VARIABLE)
    install(Path(configuration or Path.home() / ".claude") / SETTINGS_FILE)


if __name__ == "__main__":
    main()
