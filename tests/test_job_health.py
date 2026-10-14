# Copyright (c) 2026 Zhambyl Yermagambet
"""Count each job call that ends with no checked result, so a hung extension is disabled."""

from __future__ import annotations

from typing import TYPE_CHECKING, NoReturn

from baqylau_extension_api.runtime.models import ExtensionTransportError

from domain.extension_jobs import JobState
from extensions import command_dispatch, observer_models, pass_health
from extensions.models import extension_health
from repository.impl.sqlite.extension_health import SqliteExtensionHealth
from tests import (
    command_job_fixture as jobs_fixture,
    command_package_fixture as packages,
    observer_doubles,
    observer_pass_fixture,
)

if TYPE_CHECKING:
    from pathlib import Path

    from baqylau_extension_api.models import commands, observer_jobs

    from repository.contract.extension_jobs import ExtensionJob
    from tests import sqlite_repository_dependencies as repository_dependencies

TIMED_OUT = "synchronous extension call timed out"


class TimedOutObserver(observer_doubles.FakeObserver):
    """Record each call and fail it as a worker that does not answer in time."""

    def observe(self, request: observer_jobs.ObservationJobRequest) -> NoReturn:
        """Record the request and fail.

        Raises:
            ExtensionTransportError: Always.

        """
        self.requests.append(request)
        raise ExtensionTransportError(TIMED_OUT)


class TimedOutCommands(packages.FakeCommands):
    """Record each call and fail it as a worker that does not answer in time."""

    def execute(self, request: commands.CommandRequest) -> NoReturn:
        """Record the request and fail.

        Raises:
            ExtensionTransportError: Always.

        """
        self.requests.append(request)
        raise ExtensionTransportError(TIMED_OUT)


class RecordingHealth(pass_health.PassHealth):
    """Keep each reported outcome."""

    def __init__(self) -> None:
        """Start with no outcomes."""
        self.outcomes: list[tuple[str, bool]] = []

    def failed(self, extension_id: str) -> None:
        """Keep one failure."""
        self.outcomes.append((extension_id, False))

    def succeeded(self, extension_id: str) -> None:
        """Keep one success."""
        self.outcomes.append((extension_id, True))


def test_hung_observer_reaches_the_failure_limit(tmp_path: Path) -> None:
    """An observer call with no checked result counts; at the limit the host disables the extension."""
    case = observer_pass_fixture.a_case(tmp_path)
    case.accept()
    reached: list[extension_health.ExtensionHealth] = []
    tracker = pass_health.HealthTracker(
        SqliteExtensionHealth(case.database), clock=float, on_failed=reached.append,
        policy=extension_health.HealthPolicy(failure_limit=1),
    )
    package = observer_doubles.an_observer_package(TimedOutObserver(), case.runtime_revision, case.package.manifest)

    case.execute(package, health=tracker.stage("extension job", audit=lambda _owner: None))

    assert case.job().state == JobState.OUTCOME_UNKNOWN
    assert [failed.extension_id for failed in reached] == [package.manifest.extension_id]


def test_lost_command_reply_counts_as_a_failure(main: repository_dependencies.SqliteDatabase) -> None:
    """A command call with no checked result counts for its extension; a checked one counts as a success."""
    health = RecordingHealth()
    host = observer_models.JobHost(jobs_fixture.stores(main), None, health)

    failed = run(jobs_fixture.dispatch(main, TimedOutCommands()), host, "request-1")
    succeeded = run(jobs_fixture.dispatch(main, packages.FakeCommands()), host, "request-2")

    assert (failed.state, succeeded.state) == (JobState.OUTCOME_UNKNOWN, JobState.SUCCEEDED)
    assert health.outcomes == [(packages.OWNER, False), (packages.OWNER, True)]


def run(dispatch: command_dispatch.CommandDispatch, host: observer_models.JobHost, request_key: str) -> ExtensionJob:
    """Accept one command and run it with the host.

    Returns:
        The stored job after its final state.

    """
    accepted = command_dispatch.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE,
        command_dispatch.CommandSubmission(arguments=packages.ARGUMENTS, request_key=request_key),
    )
    return command_dispatch.execute_command_job(dispatch, accepted, host)
