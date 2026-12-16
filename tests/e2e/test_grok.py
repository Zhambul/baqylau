# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a real Grok session against an isolated dashboard."""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from api.runtime import ApplicationConfig
from api.sessiondata.models.entry import FileBodyResponse, MessageBodyResponse, TurnFinishedBodyResponse
from harness.impl.grok import install
from sdk.client import BaqylauClient, SessionLaunchRequest, SessionRef
from sdk.state import SessionSnapshot
from tests.e2e import grok_workspace
from tests.e2e.testkit.process import HARNESS_PARENT_ENVIRONMENT_VARIABLES, ApplicationProcess

TEST_TIMEOUT = 330
WAIT_PROMPT = """Run `sleep 30; echo done` with Shell and block_until_ms set to 0.
After it starts, run `echo checkpoint` in the foreground with Shell.
After the second command finishes, use AwaitShell on the first shell ID with block_until_ms set to 60000.
Do not poll or use other tools. When the first command finishes, reply only with READY."""


@pytest.fixture
def application_process(tmp_path: Path) -> Iterator[ApplicationProcess]:
    """Run a separate dashboard for the CLI.

    Yields:
        The test dashboard.

    """
    process = ApplicationProcess.start(ApplicationConfig(
        environment_removals=HARNESS_PARENT_ENVIRONMENT_VARIABLES,
        data_directory=tmp_path / "data", port=0, terminal="pty", notify_telegram=False, notify_webpush=False,
    ))
    try:
        yield process
    finally:
        assert process.stop() == 0


@pytest.fixture(autouse=True)
def scenario_signoff() -> None:
    """Use the local dashboard lifecycle."""


def _check_feed(client: BaqylauClient, session: SessionRef, marker: str) -> None:
    client.diagnostics.wait_until_drained()
    snapshot = client.sessions.snapshot(session)
    model = snapshot.lead().model
    assert (snapshot.session_data.session.harness, model) == ("grok", grok_workspace.MODEL)
    assert snapshot.session_data.session.finished_at is not None
    bodies = tuple(entry.body for entry in snapshot.entries)
    paths = [body.path for body in bodies if isinstance(body, FileBodyResponse)]
    assert any(path.endswith("sample.txt") for path in paths)
    assert sum(isinstance(body, TurnFinishedBodyResponse) for body in bodies) == 1
    messages = [body.content.text for body in bodies if isinstance(body, MessageBodyResponse)]
    assert messages == [grok_workspace.PROMPT, marker]


def _check_reply(client: BaqylauClient, session: SessionRef, index: int, marker: str) -> None:
    watch = client.sessions.watch(session)
    replies = watch.wait(
        "Grok to reply in the terminal",
        lambda snapshot: snapshot.messages(role="assistant")[index:] or None,
        timeout=60,
    )
    answer = replies[0].body
    assert isinstance(answer, MessageBodyResponse)
    assert marker in answer.content.text
    snapshot = watch.snapshot()
    assert snapshot.session_data.live
    assert snapshot.lead().model == grok_workspace.MODEL


def _waiting_for_shell(snapshot: SessionSnapshot) -> bool | None:
    shells = snapshot.shells()
    if not any(shell.command == "echo checkpoint" and shell.state == "succeeded" for shell in shells):
        return None
    lead = snapshot.lead()
    if lead.status == "executing" and lead.background.running_shell_ids:
        return True
    return None


def _check_terminal(client: BaqylauClient, workspace: Path, session: SessionRef) -> None:
    client.sessions.launch(SessionLaunchRequest(
        "grok", workspace=str(workspace), prompt="Reply only with RESUMED.", model=grok_workspace.MODEL,
        effort=None, resume_session_id=session.session_id,
    ))
    _check_reply(client, session, 1, "RESUMED")
    launch = client.sessions.launch(SessionLaunchRequest(
        "grok", workspace=str(workspace), prompt=WAIT_PROMPT, model=grok_workspace.MODEL, effort="low",
    ))
    interactive = client.sessions.wait_for_session(launch, timeout=60)
    client.sessions.watch(interactive).wait("Grok to wait for the background shell", _waiting_for_shell, timeout=60)
    _check_reply(client, interactive, 0, "READY")
    job, checkpoint = client.sessions.snapshot(interactive).shells()
    assert job.backgrounded and job.state == "succeeded" and "done" in job.output
    assert checkpoint.state == "succeeded"
    # Change the selection without sending a prompt to the second model.
    grok_workspace.select_model(client, interactive, "grok-4.7")
    grok_workspace.select_model(client, interactive, grok_workspace.MODEL)


# Harness limit: grok only. This test checks the Grok hook format.
@pytest.mark.drift
@pytest.mark.timeout(TEST_TIMEOUT)
def test_grok_hook_feed(application_process: ApplicationProcess, tmp_path: Path) -> None:
    """Check a CLI turn, a dashboard resume and a new terminal session."""
    workspace = tmp_path.resolve() / "workspace"
    workspace.mkdir()
    install.install(workspace / ".grok")
    marker = uuid4().hex
    (workspace / "sample.txt").write_text(marker, encoding="utf-8")
    session = SessionRef(str(uuid4()))
    with closing(BaqylauClient(application_process.endpoint.url)) as client:
        client.application.wait_until_ready()
        grok_workspace.headless(workspace, application_process.endpoint.port, session)
        _check_feed(client, session, marker)
        _check_terminal(client, workspace, session)
