# Copyright (c) 2026 Zhambyl Yermagambet
"""Check one job result and store it with its new observations in one transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models.documents import Diagnostic
from baqylau_extension_api.models.source_results import PositionedObservation

from domain.extension_jobs import JobState
from extensions import job_states
from extensions.models.observations import ObservationAppend
from repository.contract.extension_observers import ObserverSettlement
from repository.errors import EventIdentityConflictError

if TYPE_CHECKING:
    from baqylau_extension_api.models import command_results, observer_results

    from extensions.observer_models import ObserverStores, ResultOwner
    from repository.contract.extension_jobs import ExtensionJob

    type JobResult = command_results.CommandResult | observer_results.ObservationJobResult

REJECTED_CODE = "host.observations_rejected"
REJECTED_MESSAGE = "The host rejected the job's new observations."


def settle_result(
    stores: ObserverStores, owner: ResultOwner, job: ExtensionJob, job_result: JobResult,
) -> ExtensionJob:
    """Store the result and its observations together; a rejected append fails the job.

    New observations need the manager that committed the runtime, so a result
    with observations and no such manager is rejected.

    Returns:
        The stored job after its final state.

    """
    change = job_states.state_change(job, JobState(job_result.status), job_result=job_result)
    try:
        return stores.observers.settle(ObserverSettlement(change, _append(stores, owner, job, job_result)))
    except (EventIdentityConflictError, TypeError, ValueError):
        rejected = Diagnostic(code=REJECTED_CODE, message=REJECTED_MESSAGE)
        return job_states.settle(stores.jobs, job, JobState.FAILED, diagnostic=rejected, job_result=job_result)


def _append(
    stores: ObserverStores, owner: ResultOwner, job: ExtensionJob, job_result: JobResult,
) -> ObservationAppend | None:
    if not job_result.observations:
        return None
    if owner.manager_id is None:
        message = "no committed manager owns the runtime of the job"
        raise ValueError(message)
    return ObservationAppend(
        extension_id=owner.extension_id,
        manager_id=owner.manager_id,
        runtime_revision=owner.runtime_revision,
        scope=job.scope,
        observed_at=stores.clock(),
        observations=tuple(
            PositionedObservation(position=f"{job.job_id}:{index}", observation=observation)
            for index, observation in enumerate(job_result.observations)
        ),
    )
