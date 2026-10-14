# Copyright (c) 2026 Zhambyl Yermagambet
"""Fail an accepted command job when the active package no longer declares commands.

The job stayed accepted, so the engine submitted it again after every batch of
facts, and each run failed again without a record.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from baqylau_extension_api.contracts.plugin import ExtensionCapabilities, ExtensionPlugin

from api.extensions import command_service
from domain.extension_jobs import JobState
from extensions import command_dispatch, stored_requests
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages, command_run_fixture
from tests.extension_host import registry_fixture

if TYPE_CHECKING:
    from baqylau_extension_api.contracts.lifecycle import ExtensionLifecycle

    from extensions.registry_package import RegistryPackage
    from tests import sqlite_repository_dependencies as repository_dependencies


def _without_commands(package: RegistryPackage) -> RegistryPackage:
    capabilities = ExtensionCapabilities(lifecycle=cast("ExtensionLifecycle", None))
    plugin = packages.FakePlugin(extension_info=package.entry.extension_info, capabilities=capabilities)
    return replace(package, plugin=cast("ExtensionPlugin", plugin))


def test_command_of_a_removed_capability_fails(main: repository_dependencies.SqliteDatabase) -> None:
    """The active package has no commands now, so the waiting job fails once."""
    dispatch = jobs_fixture.dispatch(main, packages.FakeCommands())
    accepted = command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )
    without = replace(dispatch, packages=(_without_commands(dispatch.packages[0]),))

    job = command_dispatch.execute_command_job(without, accepted, command_run_fixture.host(main))

    assert job.state == JobState.FAILED
    assert job.diagnostic is not None
    assert command_dispatch.REMOVED_CODE in job.diagnostic


def test_command_of_an_inactive_package_waits(main: repository_dependencies.SqliteDatabase) -> None:
    """A package that is not active can return with its commands, so its job stays accepted."""
    dispatch = jobs_fixture.dispatch(main, packages.FakeCommands())
    accepted = command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )
    waiting = replace(dispatch, packages=(registry_fixture.inactive(dispatch.packages[0]),))

    job = command_dispatch.execute_command_job(waiting, accepted, command_run_fixture.host(main))

    assert job.state == JobState.ACCEPTED


def test_command_with_a_bad_stored_request_fails(main: repository_dependencies.SqliteDatabase) -> None:
    """A host update can make a stored request not valid; the job can never run, so it fails once."""
    dispatch = jobs_fixture.dispatch(main, packages.FakeCommands())
    accepted = command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )
    not_valid = replace(accepted, request="{}")

    job = command_dispatch.execute_command_job(dispatch, not_valid, command_run_fixture.host(main))

    assert job.state == JobState.FAILED
    assert job.diagnostic is not None
    assert stored_requests.INVALID_REQUEST.code in job.diagnostic


def test_command_that_an_update_removed_fails(main: repository_dependencies.SqliteDatabase) -> None:
    """The updated package still declares commands, but not this one, so the waiting job fails once."""
    dispatch = jobs_fixture.dispatch(main, packages.FakeCommands())
    accepted = command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )
    updated = replace(dispatch, packages=(_updated_without_the_command(dispatch.packages[0]),))

    job = command_dispatch.execute_command_job(updated, accepted, command_run_fixture.host(main))

    assert job.state == JobState.FAILED
    assert job.diagnostic is not None
    assert command_dispatch.STALE_CODE in job.diagnostic


def _updated_without_the_command(package: RegistryPackage) -> RegistryPackage:
    contributions = package.manifest.contributions
    renamed = contributions.commands[0].model_copy(update={"name": f"{packages.OWNER}.renamed"})
    manifest = package.manifest.model_copy(
        update={"contributions": contributions.model_copy(update={"commands": (renamed,)})},
    )
    assert package.environment is not None
    environment = package.environment.model_copy(update={"runtime_revision": "runtime-updated"})
    return replace(package, manifest=manifest, environment=environment)
