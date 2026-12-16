# Copyright (c) 2026 Zhambyl Yermagambet
"""Install the Grok hook file."""

import shlex
import sys
import tomllib
from pathlib import Path

from pydantic import BaseModel

from harness.impl.grok.definition import default_runtime_config

EVENTS = (
    "Notification",
    "SubagentStart",
    "SubagentStop",
    "SessionStart",
    "UserPromptSubmit",
    "PreToolUse",
    "PostToolUse",
    "PostToolUseFailure",
    "Stop",
    "StopFailure",
    "StopCancelled",
    "SessionEnd",
    "PreCompact",
    "PostCompact",
)


class Command(BaseModel):
    """Run the hook client without a shell."""

    type: str = "command"
    command: str
    args: tuple[str, ...]


class Group(BaseModel):
    """Apply the command to every match."""

    hooks: tuple[Command, ...]


class Settings(BaseModel):
    """Index the command groups by native event name."""

    hooks: dict[str, tuple[Group, ...]]


def install(directory: Path) -> None:
    """Write only the hook file that belongs to baqylau."""
    client = Path(__file__).resolve().parents[3] / "client/grok_hook.py"
    command = Command(command=sys.executable, args=("-I", "-S", str(client)))
    group = Group(hooks=(command,))
    settings = Settings(hooks=dict.fromkeys(EVENTS, (group,)))
    destination = directory / "hooks/baqylau.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(settings.model_dump_json(indent=2), encoding="utf-8")


def install_status(directory: Path) -> None:
    """Add the context reporter only if the user has no status line."""
    path = directory / "config.toml"
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    if "status_line" in (tomllib.loads(content).get("ui") or ()):
        return
    command = _status_command()
    addition = f'\n[ui.status_line]\ntype = "command"\ncommand = "{command}"\n'
    tomllib.loads(content + addition)
    with path.open("a", encoding="utf-8") as config:
        config.write(addition)


def _status_command() -> str:
    client = Path(__file__).resolve().parents[3] / "client/grok_hook.py"
    return shlex.join((sys.executable, "-I", "-S", str(client), "--status"))


if __name__ == "__main__":
    install(default_runtime_config().configuration_directory)
    install_status(default_runtime_config().configuration_directory)
