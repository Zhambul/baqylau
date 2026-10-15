# Copyright (c) 2026 Zhambyl Yermagambet
"""Read and write the parts of the Claude Code settings that the installer changes.

Each model keeps the keys that it does not read, because the settings file
holds the person's own keys and is written back whole.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

KEEP_UNREAD_KEYS = ConfigDict(extra="allow")
TEXT_ENCODING = "utf-8"


class HookHandler(BaseModel):
    """One command of a hook group."""

    model_config = KEEP_UNREAD_KEYS
    type: str = "command"
    command: str = ""


class HookGroup(BaseModel):
    """One matcher and its commands."""

    model_config = KEEP_UNREAD_KEYS
    hooks: tuple[HookHandler, ...] = ()


type HookGroups = tuple[HookGroup, ...]


class StatusLine(BaseModel):
    """The status line command."""

    model_config = KEEP_UNREAD_KEYS
    command: str = ""


class ClaudeSettings(BaseModel):
    """The settings document, with the hooks and the status line read."""

    model_config = ConfigDict(extra="allow", validate_by_name=True, serialize_by_alias=True)
    hooks: dict[str, HookGroups] = {}
    status_line: StatusLine | None = Field(default=None, alias="statusLine")


def read_settings(path: Path) -> ClaudeSettings:
    """Read one settings file. A file that is not there has no settings.

    Returns:
        The settings document.

    """
    if not path.exists():
        return ClaudeSettings()
    return ClaudeSettings.model_validate_json(path.read_text(encoding=TEXT_ENCODING))


def write_settings(path: Path, claude_settings: ClaudeSettings) -> None:
    """Put the whole document in place at once.

    A running Claude Code session reads this file when it changes, so it must
    never see a half-written document. The keys that were not changed are
    written as they were read. A settings file that is a symbolic link stays a
    link, because the new document goes in the place of the file that the link
    names. The new document keeps the mode of the old file.
    """
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding=TEXT_ENCODING, dir=target.parent, delete=False, suffix=".tmp",
    ) as pending:
        pending.write(f"{claude_settings.model_dump_json(indent=2, exclude_unset=True)}\n")
        staged = Path(pending.name)
    if target.exists():
        shutil.copymode(target, staged)
    staged.replace(target)
