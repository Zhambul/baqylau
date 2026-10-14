# Copyright (c) 2026 Zhambyl Yermagambet
"""Store the new observations of a command result in the same commit as the result."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from api.extensions import command_service
from domain.extension_jobs import JobState
from extensions import command_dispatch, observer_models, registry_package
from tests import command_package_fixture as packages, command_run_fixture, sqlite_repository_dependencies
from tests.extension_api import operation_samples
from tests.extension_host import lifecycle_fixture, observation_fixture

if TYPE_CHECKING:
    from pathlib import Path

    from baqylau_extension_api.models import command_results, commands

    from repository.contract.extension_jobs import ExtensionJob

NO_HEALTH = command_run_fixture.NO_HEALTH


class ObservingCommands(packages.FakeCommands):
    """Succeed and report one new observation, as the SDK lets a command do."""

    def execute(self, request: commands.CommandRequest) -> command_results.CommandSucceeded:
        """Record the request and answer with one new observation.

        Returns:
            A success with one observation.

        """
        succeeded = super().execute(request)
        return succeeded.model_copy(update={"observations": (operation_samples.observation(),)})


def test_command_result_stores_its_observations(tmp_path: Path) -> None:
    """A command's new observations become recorded input, under the manager that committed the runtime."""
    installed = observation_fixture.installed(tmp_path, operation_samples.source_manifest())
    stores = _stores(installed.store.database)
    package = _committed(packages.a_package(ObservingCommands()), installed.request.runtime_revision)
    dispatch = command_service.CommandDispatch((package,), stores.jobs)

    job = command_dispatch.execute_command_job(
        dispatch, _queued(dispatch), observer_models.JobHost(stores, lifecycle_fixture.MANAGER, NO_HEALTH),
    )

    assert job.state == JobState.SUCCEEDED
    assert len(installed.store.pending_observations(10)) == 1


def _stores(database: sqlite_repository_dependencies.SqliteDatabase) -> observer_models.ObserverStores:
    return observer_models.ObserverStores(
        observers=sqlite_repository_dependencies.SqliteExtensionObserverRepository(database),
        jobs=sqlite_repository_dependencies.SqliteExtensionJobRepository(database),
    )


def _queued(dispatch: command_service.CommandDispatch) -> ExtensionJob:
    return command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )


def _committed(package: registry_package.RegistryPackage, runtime_revision: str) -> registry_package.RegistryPackage:
    assert package.environment is not None
    environment = package.environment.model_copy(update={"runtime_revision": runtime_revision})
    return replace(package, manifest=operation_samples.source_manifest(), environment=environment)
