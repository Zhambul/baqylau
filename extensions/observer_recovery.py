# Copyright (c) 2026 Zhambyl Yermagambet
"""Stop or reconcile one stored observer job without a second observe call."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models.documents import Diagnostic
from baqylau_extension_api.models.observer_jobs import (
    ObservationCancelRequest,
    ObservationCancelResult,
    ObservationJobBinding,
    ObservationJobRequest,
    ObservationReconcileRequest,
)
from baqylau_extension_api.observers import requests as observer_requests, results as observer_results

from domain.extension_jobs import JobCancelStatus, JobState
from extensions import job_settlement, job_states, observer_calls, observer_packages

if TYPE_CHECKING:
    from baqylau_extension_api.models.documents import EncodedDocument

    from extensions.observer_models import ObserverRun, ObserverStores
    from extensions.registry_package import RegistryPackage
    from repository.contract.extension_jobs import ExtensionJob

PROVEN_STOPS = (JobCancelStatus.CANCELED, JobCancelStatus.OUTCOME_UNKNOWN)
CANCELED_BEFORE_START = Diagnostic(
    code="host.canceled_before_start", message="The job was canceled before it started, so the observer did not run.",
)


def cancel_observer_job(
    stores: ObserverStores, packages: tuple[RegistryPackage, ...], job: ExtensionJob, reason: str,
) -> tuple[ExtensionJob, ObservationCancelResult]:
    """Stop one job; only a running attempt gets a cancel call, and only a proven stop is stored.

    The host cancels a job that did not start, with no call, so the package
    of that job need not be active. A job that ended keeps its state and its
    result.

    Returns:
        The stored job and the checked acknowledgment.

    """
    current, answer = job_states.host_cancel(stores.jobs, job, CANCELED_BEFORE_START)
    if answer is None:
        return _cancel_running(stores, observer_packages.observer_package(packages, current.owner), current, reason)
    binding = ObservationJobBinding.model_validate_json(current.binding)
    return current, ObservationCancelResult(binding=binding, status=answer)


def _cancel_running(
    stores: ObserverStores, package: observer_packages.ObserverPackage, job: ExtensionJob, reason: str,
) -> tuple[ExtensionJob, ObservationCancelResult]:
    binding = observer_calls.current_binding(package, ObservationJobBinding.model_validate_json(job.binding))
    cancel_request = observer_requests.validate_observation_cancel(package.manifest, ObservationCancelRequest(
        binding=binding, reason=reason,
    ))
    cancel_result = observer_results.validate_observation_cancel_result(
        cancel_request, package.observer.cancel_observation(cancel_request),
    )
    if JobCancelStatus(cancel_result.status) not in PROVEN_STOPS:
        return job, cancel_result
    stopped = JobState(cancel_result.status)
    return job_states.settle(stores.jobs, job, stopped, diagnostic=cancel_result.diagnostic), cancel_result


def reconcile_observer_job(
    stores: ObserverStores, observer_run: ObserverRun, job: ExtensionJob, receipt: EncodedDocument | None,
) -> ExtensionJob:
    """Inspect an uncertain attempt without running observe again, then settle it.

    Only a job whose outcome is not known is inspected. Any other job is
    returned as it is stored, so a queued job still runs.

    Returns:
        The stored job after the reconciled outcome.

    """
    if job.state != JobState.OUTCOME_UNKNOWN:
        return job
    package = observer_run.package
    observation = observer_calls.current_attempt(package, ObservationJobRequest.model_validate_json(job.request))
    reconcile_request = observer_requests.validate_observation_reconcile(
        package.manifest, package.schemas, ObservationReconcileRequest(observation=observation, receipt=receipt),
    )
    reply = package.observer.reconcile_observation(reconcile_request)
    job_result = observer_calls.checked_result(package, reconcile_request.observation.binding, reply)
    return job_settlement.settle_result(stores, observer_run.owner, job, job_result)
