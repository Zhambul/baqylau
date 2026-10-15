# Copyright (c) 2026 Zhambyl Yermagambet
"""The installer changes only its own parts of the Claude Code settings file."""

from __future__ import annotations

import json
import stat
from typing import TYPE_CHECKING

import pytest

from harness.impl.claude_code import install, settings_models

if TYPE_CHECKING:
    from pathlib import Path

TEXT_ENCODING = "utf-8"
PERSON_SETTINGS = json.dumps({"model": "fable"})
SETTINGS_MODE = 0o644
OLD_SHIM = "/old/venv/bin/python /old/baqylau/client/claude_statusline.py"
HOME_SCRIPT = "~/statusline.sh"


@pytest.mark.parametrize(
    ("shim", "own_command"),
    [
        (OLD_SHIM, HOME_SCRIPT),
        (OLD_SHIM, "bash $HOME/statusline.sh 2>/dev/null"),
        ("'/my baqylau/client/claude_statusline.py'", HOME_SCRIPT),
    ],
)
def test_direct_status_line_keeps_the_shell_text(shim: str, own_command: str) -> None:
    """Claude Code gives the command to a shell, so the shell must get the same text."""
    status_line = settings_models.StatusLine(command=f"{shim} {own_command}")

    assert install.direct_status_line(status_line).command == own_command


def test_installer_keeps_a_linked_settings_file(tmp_path: Path) -> None:
    """A settings file that links to a dotfiles folder stays a link."""
    linked = tmp_path / "dotfiles" / install.SETTINGS_FILE
    linked.parent.mkdir()
    linked.write_text(PERSON_SETTINGS, encoding=TEXT_ENCODING)
    path = tmp_path / "claude" / install.SETTINGS_FILE
    path.parent.mkdir()
    path.symlink_to(linked)

    install.install(path)

    assert path.is_symlink()
    assert settings_models.read_settings(linked).hooks


def test_installer_keeps_the_settings_mode(tmp_path: Path) -> None:
    """The installer does not change who can read the settings file."""
    path = tmp_path / install.SETTINGS_FILE
    path.write_text(PERSON_SETTINGS, encoding=TEXT_ENCODING)
    path.chmod(SETTINGS_MODE)

    install.install(path)

    assert stat.S_IMODE(path.stat().st_mode) == SETTINGS_MODE
