# Copyright (c) 2026 Zhambyl Yermagambet
"""Run accepted command and observer jobs on one bounded background executor."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from threading import Lock
from typing import TYPE_CHECKING

from audit.failures import FailureContext
from domain.extension_jobs import JobKind, JobState
from extensions import (
    command_dispatch,
    job_executor_services,
    job_requests,
    job_scheduling_contract,
    observer_execution,
    observer_models,
    registry_package,
    runtime_identity,
)
from extensions.job_states import stop_failed_run

if TYPE_CHECKING:
    from extensions.registry_snapshot import RuntimeSnapshot
    from extensions.source_scope_contract import ExtensionScopeRegistry

JOB_WORKERS = 1


@dataclass(frozen=True)
class JobExecutor(job_scheduling_contract.JobScheduling):
    """Dispatch accepted jobs outside the request and engine threads."""

    services: job_executor_services.JobExecutorServices
    pool: ThreadPoolExecutor
    queued: set[job_requests.JobKey] = field(default_factory=set)
    lock: Lock = field(default_factory=Lock)

    def submit(self, job_key: job_requests.JobKey) -> None:
        """Schedule one accepted job unless it is already queued."""
        with self.lock:
            if job_key in self.queued:
                return
            self.queued.add(job_key)
        self.pool.submit(self._run, job_key)

    def submit_accepted(self, limit: int) -> int:
        """Schedule the oldest accepted jobs of the active packages that are not already queued.

        A job of a package that is not active waits and is not read. So it does
        not run again after each batch, and it does not hold back the jobs of
        active packages.

        Returns:
            The number of accepted jobs read.

        """
        if _switch_pending(self.services.manager):
            return 0
        with self.services.registry.read_snapshot() as read:
            owners = registry_package.active_owners(read.snapshot.packages)
        accepted = self.services.stores.jobs.jobs_in_state(JobState.ACCEPTED, limit, owners)
        for job in accepted:
            self.submit(job_requests.JobKey(job.owner, job.scope, job.job_id))
        return len(accepted)

    def close(self) -> None:
        """Stop accepting work and wait for the running job."""
        self.pool.shutdown(wait=True, cancel_futures=False)

    def _run(self, job_key: job_requests.JobKey) -> None:
        try:
            self._run_outside_switch(job_key)
        except Exception:  # noqa: BLE001 -- Record why, then leave the failed job for reconciliation.
            self.services.failures.record("job run", FailureContext(source=job_key.owner))
            stop_failed_run(self.services.stores.jobs, job_key)
        finally:
            with self.lock:
                self.queued.discard(job_key)

    def _run_outside_switch(self, job_key: job_requests.JobKey) -> None:
        if _switch_pending(self.services.manager):
            # A job that was queued before the switch began stays accepted; it runs after the switch.
            return
        with _held(self.services.scopes, job_key), self.services.registry.read_snapshot() as read:
            self._dispatch(read.snapshot, job_key)

    def _dispatch(self, snapshot: RuntimeSnapshot, job_key: job_requests.JobKey) -> None:
        services = self.services
        job = services.stores.jobs.read(job_key.owner, job_key.scope, job_key.job_id)
        if job is None or job.state != JobState.ACCEPTED:
            return
        manager_id = _manager_id(services.manager, snapshot)
        with self._grant(snapshot, job_key):
            if job.kind == JobKind.COMMAND:
                command_dispatch.execute_command_job(
                    command_dispatch.CommandDispatch(snapshot.packages, services.stores.jobs, services.policy),
                    job,
                    observer_models.JobHost(services.stores, manager_id, services.health),
                )
            elif manager_id is not None:
                observer_context = observer_models.ObserverJobContext(
                    snapshot.packages, manager_id, services.policy, services.health,
                )
                observer_execution.run_observer_job(services.stores, observer_context, job)

    def _grant(self, snapshot: RuntimeSnapshot, job_key: job_requests.JobKey) -> AbstractContextManager[object]:
        """Open the root call grant of one job, which ends with the job's call deadline.

        Returns:
            The grant, or no grant when the job's package is not active.

        """
        for package in snapshot.packages:
            if package.manifest.extension_id == job_key.owner and package.environment is not None:
                seconds = self.services.limits.job_seconds(package.manifest)
                return self.services.ledger.root(package.environment, job_key.scope, seconds)
        return nullcontext()


def open_job_executor(services: job_executor_services.JobExecutorServices) -> JobExecutor:
    """Start one serial job executor; a running job keeps its scope's sources active.

    Returns:
        The executor with its own background thread.

    """
    return JobExecutor(
        services=services,
        pool=ThreadPoolExecutor(max_workers=JOB_WORKERS, thread_name_prefix="baqylau-extension-job"),
    )


def _manager_id(manager: runtime_identity.ManagerStateReads | None, snapshot: RuntimeSnapshot) -> str | None:
    if manager is None:
        return None
    return runtime_identity.snapshot_manager_id(manager.read_state(), snapshot.directory.runtime_revision)


def _switch_pending(manager: runtime_identity.ManagerStateReads | None) -> bool:
    """Tell whether a prepared runtime waits to replace the active one.

    No job can run then, and each attempt borrows the registry, which the switch needs free. Jobs that ran one
    after another kept it busy, so a package reload waited for minutes.

    Returns:
        True while a switch is pending.

    """
    return manager is not None and manager.read_state().switch_pending


def _held(scopes: ExtensionScopeRegistry | None, job_key: job_requests.JobKey) -> AbstractContextManager[object]:
    return nullcontext() if scopes is None else scopes.hold_scope(job_key.scope)
