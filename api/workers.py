# Copyright (c) 2026 Zhambyl Yermagambet
"""Own the daemon work that runs beside the request loop."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from api import job_workers, worker_plans
from api.worker_group import WorkerGroup
from app import (
    provider_extension_runtime,
    provider_harness_sessions,
    provider_reactions,
    provider_runtime as runtime_providers,
    provider_uploads as upload_providers,
)
from app.injection import Instances, resolve, seed

if TYPE_CHECKING:
    from collections.abc import Iterator

    from extensions.manager_contract import ExtensionManager


def _start_workers(instances: Instances, extensions: ExtensionManager) -> WorkerGroup:
    try:
        group, plans = _prepare_workers(instances, extensions)
    except BaseException:
        extensions.close()
        raise
    group.start(plans)
    return group


def _prepare_workers(
    instances: Instances, extensions: ExtensionManager,
) -> tuple[WorkerGroup, tuple[worker_plans.WorkerPlan, ...]]:
    group = WorkerGroup(
        (), resolve(instances, runtime_providers.model_terminal), resolve(instances, provider_reactions.pane_reaction),
        resolve(instances, runtime_providers.terminal_plugin), extensions,
        resolve(instances, provider_harness_sessions.hook_recorder),
    )
    return group, worker_plans.plans(instances)


@contextmanager
def background_workers(instances: Instances) -> Iterator[None]:
    """Start daemon workers on entry and stop them on exit."""
    # Attachments are pruned from the row, not from directory timestamps.
    resolve(instances, upload_providers.uploads).prune()
    # A display read uses the last terminal read and asks the terminal nothing.
    # Read the windows once before the daemon serves, so that a restarted daemon
    # shows its live sessions as live at once.
    resolve(instances, runtime_providers.terminal_plugin).metadata.windows()
    factory = resolve(instances, provider_extension_runtime.extension_manager_factory)
    extensions = factory.open_manager()
    # The job executor reports to the extension health, which needs the daemon's own runtime manager.
    seed(instances, provider_extension_runtime.extension_runtime, provider_extension_runtime.RuntimeManager(extensions))
    with job_workers.job_executor(instances, extensions) as jobs:
        jobs.submit_accepted(job_workers.RECOVERY_JOB_LIMIT)
        workers = _start_workers(instances, extensions)
        try:
            yield
        finally:
            workers.close()
