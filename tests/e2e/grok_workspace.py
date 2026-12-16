# Copyright (c) 2026 Zhambyl Yermagambet
"""Prepare the temporary workspace for the native Grok hooks."""

import os
import subprocess  # noqa: S404 -- Run the installed CLI.
from pathlib import Path

import pytest

from harness.impl.grok import definition, install
from sdk.client import BaqylauClient, SessionRef

MODEL = "muse-ember-1.1"
PROMPT = "Read sample.txt with the ReadFile tool. Reply only with its contents."
MODEL_TIMEOUT = 15
TRUST_TIMEOUT = 20


@pytest.fixture(autouse=True)
def grok_workspace(request: pytest.FixtureRequest) -> None:
    """Enable hooks only for Grok examples in the generated test repository."""
    name = request.node.name
    if "[grok-" not in name or "workspace" not in request.fixturenames:
        return
    workspace = Path(request.getfixturevalue("workspace"))
    if any(case in name for case in ("reports_exact_repository", "main_checkout", "git_package_reads")):
        repository = request.getfixturevalue("repository_workspace")
        _prepare(Path(repository.repository_root))
        workspace = Path(repository.working_directory)
    _prepare(workspace)


def _prepare(workspace: Path) -> None:
    runtime = definition.default_runtime_config()
    if not (runtime.configuration_directory / "hooks/baqylau.json").exists():
        install.install(workspace / ".grok")
    subprocess.run(  # noqa: S603 -- Only the test repository created by the workspace fixture.
        (runtime.executable, "--trust", "inspect"),
        cwd=workspace, capture_output=True, check=True, timeout=TRUST_TIMEOUT,
    )


def select_model(client: BaqylauClient, interactive: SessionRef, model: str) -> None:
    """Check that the dashboard observes the native model change."""
    receipt = client.sessions.select_model(interactive, model)
    assert receipt.outcome.status == "acknowledged", receipt
    client.sessions.watch(interactive).wait(
        "Grok to report the selected model",
        lambda snapshot: snapshot.lead().model == model or None,
        timeout=MODEL_TIMEOUT,
    )


def headless(workspace: Path, port: int, session: SessionRef) -> None:
    """Send a file request to the CLI."""
    environment = {**os.environ, "BAQYLAU_DASHBOARD_PORT": str(port)}
    environment.pop("KITTY_WINDOW_ID", None)
    subprocess.run(  # noqa: S603 -- Fixed arguments and a generated session ID.
        (definition.default_runtime_config().executable, "--trust", "--no-memory", "--no-subagents",
         "--session-id", session.session_id, "--model", MODEL, "-p", PROMPT),
        cwd=workspace, env=environment, check=True, timeout=100,
    )
