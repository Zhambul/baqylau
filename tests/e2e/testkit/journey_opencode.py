# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the OpenCode2 part of a real terminal launch."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from harness.impl.opencode2 import install

if TYPE_CHECKING:
    from pathlib import Path

    from harness.runtime import HarnessRuntimeConfig
    from sdk.client import SessionRef
    from tests.e2e.testkit.references import SessionSpec

# Each terminal starts its own private server, as a dashboard launch does.
# Without this option, the CLI uses the native background service and starts it
# when it does not run. All OpenCode2 servers on this computer use one native
# store. At its start, a service resumes each session that has a claim in that
# store, also a session that a live private server runs. It stops the tool of
# that session and runs the next step itself. Thus a service start in one test
# stops the work of the other tests and of the person who uses this computer.
PRIVATE_SERVER_OPTION = "--standalone"


def launch_arguments(resume: SessionRef | None, prompt: str) -> tuple[str, ...]:
    """Return OpenCode2 launch arguments.

    The native TUI reads the installed configuration and starts a private server.

    Returns:
        OpenCode2 launch arguments.

    """
    arguments = [PRIVATE_SERVER_OPTION]
    if resume is not None:
        arguments.extend(("--session", resume.session_id))
    if prompt.strip():
        # The native side puts this in the draft. It does not send it.
        arguments.extend(("--prompt", prompt))
    return tuple(arguments)


def native_model(spec: SessionSpec) -> str:
    """Return the native model of one session with its effort.

    Returns:
        The native model, with the effort when the case selects one.

    """
    return f"{spec.model}#{spec.effort}" if spec.effort else spec.model


def launch_environment(
    spec: SessionSpec,
    runtime: HarnessRuntimeConfig,
    dashboard_port: int,
) -> dict[str, str]:
    """Install the native configuration used by a normal terminal launch.

    Returns:
        The native configuration names for one launch.

    """
    configuration_home = _configuration_home(runtime)
    native_directory = configuration_home / "opencode"
    install.install(native_directory)
    (native_directory / "opencode.json").write_text(
        TerminalConfiguration(model=native_model(spec)).model_dump_json(),
    )
    environment = {
        "XDG_CONFIG_HOME": str(configuration_home),
        "OPENCODE_CONFIG_DIR": str(native_directory),
        "XDG_STATE_HOME": str(configuration_home / "state"),
        "BAQYLAU_OPENCODE_LOG_DIR": str(runtime.configuration_directory),
        "BAQYLAU_DASHBOARD_PORT": str(dashboard_port),
    }
    if runtime.settings_file is not None:
        environment["OPENCODE_CONFIG"] = str(runtime.settings_file)
    return environment


class TerminalConfiguration(BaseModel):
    """Select the test model through the normal native configuration file."""

    model: str


def _configuration_home(runtime: HarnessRuntimeConfig) -> Path:
    return runtime.configuration_directory.parent / "opencode2-terminal-home"
