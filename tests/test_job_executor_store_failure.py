# Copyright (c) 2026 Zhambyl Yermagambet
"""Mark a job as outcome unknown when its result cannot be stored after the call."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from api.extensions import command_service
from domain.extension_jobs import JobState
from extensions import job_requests, job_states, observer_models, registry_package
from repository.contract.extension_observers import ExtensionObserverRepository
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages, job_executor_fixture
from tests.sqlite_test_models import main  # noqa: F401 -- fixture

if TYPE_CHECKING:
    from tests import sqlite_repository_dependencies as repository_dependencies


@dataclass(frozen=True)
class LockedObservers:
    """Use the real observer store, but meet a locked database at the result write."""

    inner: ExtensionObserverRepository

    def settle(self, _settlement: object) -> None:
        """Fail as a busy store does.

        Raises:
            sqlite3.OperationalError: Always.

        """
        message = "database is locked"
        raise sqlite3.OperationalError(message)

    def __getattr__(self, name: str) -> object:
        """Read every other operation from the real store.

        Returns:
            The real store's attribute.

        """
        return getattr(self.inner, name)


def _locked(stores: observer_models.ObserverStores) -> observer_models.ObserverStores:
    locked = cast("ExtensionObserverRepository", LockedObservers(stores.observers))
    return observer_models.ObserverStores(locked, stores.jobs)


def _run_with_locked_result(
    package: registry_package.RegistryPackage, stores: observer_models.ObserverStores,
) -> job_requests.JobKey:
    dispatch = command_service.CommandDispatch((package,), stores.jobs)
    accepted = command_service.accept_command(
        dispatch, packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )
    job_key = job_requests.JobKey(packages.OWNER, packages.SCOPE, accepted.job_id)
    executor = job_executor_fixture.an_executor(packages.FakeRegistry((package,)), _locked(stores))
    with closing(executor):
        executor.submit(job_key)
    return job_key


def test_store_error_leaves_job_reconcilable(main: repository_dependencies.SqliteDatabase) -> None:  # noqa: F811
    """The command ran, so the job must not stay running: only an outcome-unknown job can be reconciled."""
    fake = packages.FakeCommands()
    stores = jobs_fixture.stores(main)
    job_key = _run_with_locked_result(packages.a_package(fake), stores)
    job = stores.jobs.read(job_key.owner, job_key.scope, job_key.job_id)

    assert len(fake.requests) == 1
    assert job is not None
    assert job.state == JobState.OUTCOME_UNKNOWN
    assert job_states.FAILED_RUN.code in (job.diagnostic or "")
