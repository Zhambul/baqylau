# Copyright (c) 2026 Zhambyl Yermagambet
"""Run command jobs as the job executor does, and stop the daemon while one runs."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from api.extensions import command_service
from domain import extension_jobs, ids as domain_ids
from extensions import command_dispatch, job_control, observer_models, pass_health
from repository.contract.extension_jobs import JobStateChange
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages

if TYPE_CHECKING:
    from baqylau_extension_api.models import commands, scopes

    from extensions.registry_package import RegistryPackage
    from repository.contract.extension_jobs import ExtensionJob
    from tests import sqlite_repository_dependencies as repository_dependencies

RESTARTED_REVISION = "runtime-restarted"
NO_HEALTH = pass_health.AuditOnlyHealth(lambda _owner: None)


def restarted(package: RegistryPackage) -> RegistryPackage:
    """Select the same package and settings in the new runtime of the next daemon start.

    Returns:
        The package with a new runtime revision.

    """
    assert package.environment is not None
    environment = package.environment.model_copy(update={"runtime_revision": RESTARTED_REVISION})
    return replace(package, environment=environment)


def host(main: repository_dependencies.SqliteDatabase, manager_id: str | None = None) -> observer_models.JobHost:
    """Build the host of a command run over the real stores, with no health report.

    Returns:
        The job host.

    """
    return observer_models.JobHost(jobs_fixture.stores(main), manager_id, NO_HEALTH)


def run_command(
    main: repository_dependencies.SqliteDatabase,
    dispatch: command_service.CommandDispatch,
    command_id: str = packages.COMMAND_ID,
    scope: scopes.ExtensionScope = packages.SCOPE,
) -> ExtensionJob:
    """Accept one command and run it as the job executor does.

    Returns:
        The stored job after its final state.

    """
    accepted = command_service.accept_command(dispatch, packages.OWNER, command_id, scope, packages.a_request())
    return command_dispatch.execute_command_job(dispatch, accepted, host(main))


def seed_lost_job(
    main: repository_dependencies.SqliteDatabase, binding: commands.CommandBinding, request_document: str,
) -> None:
    """Store one command job that ran when the daemon stopped, so the next start marked its outcome unknown."""
    jobs_fixture.seed_job(main, binding, request_document)
    jobs = jobs_fixture.job_store(main)
    jobs.update_state(JobStateChange(
        owner=packages.OWNER, scope=packages.SCOPE, job_id=domain_ids.ExtensionJobId(binding.job_id),
        expected_revision=1, state=extension_jobs.JobState.RUNNING,
    ))
    job_control.recover_jobs(jobs, 1)
