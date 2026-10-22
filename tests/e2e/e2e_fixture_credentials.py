# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the isolated Claude profile of each worker and its current credentials."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from tests.e2e import (
    e2e_fixture_dependencies as fixture_dependencies,
    e2e_fixture_journeys,
    e2e_fixture_reporting,
    e2e_fixture_usage,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

TEXT_ENCODING = "utf-8"
SESSION_SCOPE: Literal["session"] = "session"
CLAUDE_CONFIG_DIRECTORY_VARIABLE = "CLAUDE_CONFIG_DIR"
CLAUDE_MANAGED_SETTINGS_VARIABLE = "CLAUDE_CODE_MANAGED_SETTINGS_PATH"


@fixture_dependencies.application.pytest.fixture(scope=SESSION_SCOPE)
def isolated_claude_home(
    tmp_path_factory: fixture_dependencies.application.pytest.TempPathFactory,
) -> Iterator[fixture_dependencies.application.Path]:
    """Create one writable Claude profile per xdist worker.

    Yields:
        The isolated Claude profile directory.

    """
    source = claude_configuration_source()
    destination = tmp_path_factory.mktemp("baqylau-e2e-claude-home")
    e2e_fixture_reporting.copy_claude_credentials(source, destination)
    e2e_fixture_usage.copy_optional_claude_settings(source, destination)
    e2e_fixture_journeys.copy_isolated_claude_settings(source, destination)
    managed_settings = destination / "managed-settings.json"
    managed_settings.write_text("{}", encoding=TEXT_ENCODING)
    previous = fixture_dependencies.standard.os.environ.get(CLAUDE_CONFIG_DIRECTORY_VARIABLE)
    previous_managed_settings = fixture_dependencies.standard.os.environ.get(CLAUDE_MANAGED_SETTINGS_VARIABLE)
    fixture_dependencies.standard.os.environ[CLAUDE_CONFIG_DIRECTORY_VARIABLE] = str(destination)
    fixture_dependencies.standard.os.environ[CLAUDE_MANAGED_SETTINGS_VARIABLE] = str(managed_settings)
    try:
        yield destination
    finally:
        if previous is None:
            fixture_dependencies.standard.os.environ.pop(CLAUDE_CONFIG_DIRECTORY_VARIABLE, None)
        else:
            fixture_dependencies.standard.os.environ[CLAUDE_CONFIG_DIRECTORY_VARIABLE] = previous
        if previous_managed_settings is None:
            fixture_dependencies.standard.os.environ.pop(CLAUDE_MANAGED_SETTINGS_VARIABLE, None)
        else:
            fixture_dependencies.standard.os.environ[CLAUDE_MANAGED_SETTINGS_VARIABLE] = previous_managed_settings


@fixture_dependencies.application.pytest.fixture(autouse=True)
def current_claude_credentials(isolated_claude_home: fixture_dependencies.application.Path) -> None:
    """Copy the current Claude credentials before each scenario.

    The access token lives some hours. A worker that kept the copy of its
    start used an old token after the user's Claude Code had got a new one,
    and each later scenario on that worker failed with "Login expired".
    """
    e2e_fixture_reporting.copy_claude_credentials(claude_configuration_source(), isolated_claude_home)


def claude_configuration_source() -> fixture_dependencies.application.Path:
    """Return the Claude configuration directory of the person who runs the tests.

    Returns:
        The directory that `CLAUDE_CONFIG_DIR` names, or `~/.claude`.

    """
    return fixture_dependencies.application.Path(
        fixture_dependencies.standard.os.environ.get(
            CLAUDE_CONFIG_DIRECTORY_VARIABLE,
            fixture_dependencies.application.Path.home() / ".claude",
        ),
    )
