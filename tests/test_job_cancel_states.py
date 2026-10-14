# Copyright (c) 2026 Zhambyl Yermagambet
"""Cancel and reconcile only the command jobs that their state allows."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api.extensions import command_service
from domain.extension_jobs import JobCancelStatus, JobState
from extensions import command_dispatch
from extensions.job_requests import JobCancelSubmission, JobKey, JobReconcileSubmission
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages, command_run_fixture

if TYPE_CHECKING:
    from repository.contract.extension_jobs import ExtensionJob
    from tests import sqlite_repository_dependencies as repository_dependencies


def queued_job(dispatch: command_service.CommandDispatch) -> ExtensionJob:
    """Accept one command that does not run yet.

    Returns:
        The accepted job.

    """
    return command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )


def job_key(job: ExtensionJob) -> JobKey:
    """Name one stored job.

    Returns:
        The key of the job.

    """
    return JobKey(job.owner, job.scope, job.job_id)


def test_cancel_stops_a_queued_command(main: repository_dependencies.SqliteDatabase) -> None:
    """The host cancels a job that did not start; the command capability is not asked."""
    fake_commands = packages.FakeCommands(cancel_status="not_running")
    dispatch = jobs_fixture.dispatch(main, fake_commands)
    queued = queued_job(dispatch)

    outcome = jobs_fixture.control(main, fake_commands).cancel(
        job_key(queued), JobCancelSubmission(expected_revision=queued.revision, reason="stop"),
    )

    assert outcome.status == JobCancelStatus.CANCELED
    job = command_dispatch.execute_command_job(dispatch, queued, command_run_fixture.host(main))
    assert job.state == JobState.CANCELED
    assert not fake_commands.requests


def test_cancel_keeps_a_finished_command(main: repository_dependencies.SqliteDatabase) -> None:
    """A cancel after the end changes nothing, also when the capability answers that the outcome is unknown."""
    fake_commands = packages.FakeCommands(cancel_status="outcome_unknown")
    done = command_run_fixture.run_command(main, jobs_fixture.dispatch(main, fake_commands))

    outcome = jobs_fixture.control(main, fake_commands).cancel(
        job_key(done), JobCancelSubmission(expected_revision=done.revision, reason="stop"),
    )

    stored = jobs_fixture.job_store(main).read(done.owner, done.scope, done.job_id)
    assert outcome.status == JobCancelStatus.NOT_RUNNING
    assert stored == done


def test_reconcile_keeps_a_queued_command(main: repository_dependencies.SqliteDatabase) -> None:
    """Only a job with an unknown outcome is inspected, so a queued command still runs later."""
    dispatch = jobs_fixture.dispatch(main, packages.FakeCommands())
    queued = queued_job(dispatch)
    control = jobs_fixture.control(main, packages.FakeCommands())

    job = control.reconcile(job_key(queued), JobReconcileSubmission())

    assert job == queued
    ran = command_dispatch.execute_command_job(dispatch, queued, command_run_fixture.host(main))
    assert ran.state == JobState.SUCCEEDED
