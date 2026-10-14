# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep command jobs valid when a restart or another extension's change starts a new runtime."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.runtime import commands as runtime_commands, worker_models
from baqylau_extension_api.schemas import SchemaSet

from api.extensions import command_service
from domain.extension_jobs import JobState
from domain.ids import ExtensionJobId
from extensions import command_dispatch, job_control
from extensions.job_requests import JobKey, JobReconcileSubmission
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages, command_run_fixture
from tests.extension_api import operation_samples

if TYPE_CHECKING:
    from tests import sqlite_repository_dependencies as repository_dependencies


def worker_side() -> runtime_commands.WorkerCommands:
    """Wrap the command double in the worker's checks, as the worker of the restarted runtime runs it.

    Returns:
        The command capability that refuses a call of another runtime.

    """
    package = command_run_fixture.restarted(packages.a_package(packages.FakeCommands()))
    assert package.environment is not None
    load = worker_models.WorkerLoadRequest(manifest=package.manifest, environment=package.environment)
    return runtime_commands.WorkerCommands(packages.FakeCommands(), load, SchemaSet(package.manifest.schemas))


def test_restart_keeps_a_queued_command(main: repository_dependencies.SqliteDatabase) -> None:
    """A command queued before a restart runs in the new runtime of the same package and settings."""
    fake_commands = packages.FakeCommands()
    queued = command_service.accept_command(
        jobs_fixture.dispatch(main, fake_commands), packages.OWNER, packages.COMMAND_ID, packages.SCOPE,
        packages.a_request(),
    )
    restarted = command_service.CommandDispatch(
        (command_run_fixture.restarted(packages.a_package(fake_commands)),), jobs_fixture.job_store(main),
    )

    job = command_dispatch.execute_command_job(restarted, queued, command_run_fixture.host(main))

    assert job.state == JobState.SUCCEEDED
    assert fake_commands.requests[0].binding.runtime_revision == command_run_fixture.RESTARTED_REVISION


def test_reconcile_binds_the_restarted_runtime(main: repository_dependencies.SqliteDatabase) -> None:
    """A job lost at a restart reconciles with the worker of the new runtime, which refuses an older revision."""
    request = operation_samples.command_request()
    command_run_fixture.seed_lost_job(main, request.binding, request.model_dump_json())
    package = command_run_fixture.restarted(packages.a_package(worker_side()))
    control = job_control.JobControl((package,), jobs_fixture.stores(main), None)

    job = control.reconcile(
        JobKey(packages.OWNER, packages.SCOPE, ExtensionJobId(request.binding.job_id)), JobReconcileSubmission(),
    )

    assert job.state == JobState.SUCCEEDED
