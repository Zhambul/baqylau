# Copyright (c) 2026 Zhambyl Yermagambet
"""Run one job executor with one worker over the supplied registry and stores."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from typing import TYPE_CHECKING, cast

from baqylau_extension_api.runtime.call_grants import HostCallLedger

from audit.failures import CoalescingFailureRecorder
from extensions import control_policy, job_executor, job_executor_services
from extensions.models.workers import WorkerPolicy
from tests import command_job_fixture as jobs_fixture, command_run_fixture, foundation_test_events

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from extensions import observer_models, pass_health, registry_contract, runtime_identity
    from repository.impl.sqlite.connection import SqliteDatabase


def an_executor(
    registry: object,
    observer_stores: observer_models.ObserverStores,
    manager: object = None,
    policy: control_policy.ExtensionControlPolicy | None = None,
    health: pass_health.PassHealth = command_run_fixture.NO_HEALTH,
) -> job_executor.JobExecutor:
    """Build the executor with one worker thread; with no manager, no manager is committed.

    Returns:
        The executor; the caller closes it.

    """
    services = job_executor_services.JobExecutorServices(
        registry=cast("registry_contract.ExtensionRegistry", registry),
        stores=observer_stores,
        manager=cast("runtime_identity.ManagerStateReads", manager),
        failures=CoalescingFailureRecorder(foundation_test_events.RecordingAudit(), "extension job"),
        health=health,
        ledger=HostCallLedger(),
        limits=WorkerPolicy(),
        policy=control_policy.ExtensionControlPolicy() if policy is None else policy,
    )
    return job_executor.JobExecutor(services=services, pool=ThreadPoolExecutor(max_workers=1))


@contextmanager
def open_executor(
    registry: object, main: SqliteDatabase, release: Callable[[], object] | None = None,
) -> Iterator[job_executor.JobExecutor]:
    """Run the executor over the real job stores, and close it at the end.

    The release callback runs before the close, so a blocked job can finish.

    Yields:
        The running executor.

    """
    executor = an_executor(registry, jobs_fixture.stores(main))
    with ExitStack() as cleanup:
        cleanup.callback(executor.close)
        if release is not None:
            cleanup.callback(release)
        yield executor
