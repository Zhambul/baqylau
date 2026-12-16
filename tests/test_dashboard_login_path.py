# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the PATH that the dashboard daemon gives to launched harnesses."""

from __future__ import annotations

import os
import subprocess  # noqa: S404 -- Fake the login shell result.
from unittest.mock import Mock

import pytest

from dashboard import cli_server

PATH_NAME = "PATH"
LOGIN_PATH = "/login/bin:/usr/bin:/bin"
LAUNCHD_PATH = "/usr/bin:/bin"
MARKED_LOGIN_PATH = f"{cli_server.PATH_MARKER}{LOGIN_PATH}{cli_server.PATH_MARKER}"


def _shell_output(stdout: str) -> Mock:
    return Mock(return_value=subprocess.CompletedProcess((), 0, stdout=stdout, stderr=""))


def test_daemon_uses_login_shell_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify the daemon replaces the launchd PATH with the login shell PATH."""
    monkeypatch.setenv(PATH_NAME, LAUNCHD_PATH)
    monkeypatch.setattr(subprocess, "run", _shell_output(MARKED_LOGIN_PATH))

    cli_server.use_login_shell_path()

    assert os.environ[PATH_NAME] == LOGIN_PATH


def test_login_path_ignores_shell_startup_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify startup text from the shell does not change the PATH."""
    stdout = f"\x1b]1337;ShellIntegrationVersion=14\x07welcome\n{MARKED_LOGIN_PATH}\nbye"
    monkeypatch.setattr(subprocess, "run", _shell_output(stdout))

    assert cli_server.login_shell_path() == LOGIN_PATH


@pytest.mark.parametrize(
    "shell_run",
    [
        _shell_output(""),
        _shell_output("no marker"),
        _shell_output(cli_server.PATH_MARKER * 2),
        Mock(side_effect=subprocess.TimeoutExpired("shell", cli_server.LOGIN_SHELL_TIMEOUT_SECONDS)),
        Mock(side_effect=OSError("no shell")),
    ],
    ids=["empty", "no marker", "empty path", "timeout", "no shell"],
)
def test_daemon_keeps_path_when_login_shell_fails(monkeypatch: pytest.MonkeyPatch, shell_run: Mock) -> None:
    """Verify the daemon keeps its own PATH when the login shell gives no PATH."""
    monkeypatch.setenv(PATH_NAME, LAUNCHD_PATH)
    monkeypatch.setattr(subprocess, "run", shell_run)

    cli_server.use_login_shell_path()

    assert os.environ[PATH_NAME] == LAUNCHD_PATH
