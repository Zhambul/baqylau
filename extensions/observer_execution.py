# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the host policy and the cause chain, then run one accepted observer job outside the engine thread."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models.documents import Diagnostic
from baqylau_extension_api.models.observer_jobs import ObservationJobRequest
from baqylau_extension_api.observers.registration import observer_selection

from domain.extension_jobs import JobState
from domain.ids import CanonicalEventId
from extensions import job_settlement, job_states, observer_calls, observer_packages, registry_package, stored_requests
from extensions.observer_models import ObserverRun

if TYPE_CHECKING:
    from extensions.observer_models import ObserverJobContext, ObserverStores
    from extensions.pass_health import PassHealth
    from repository.contract.extension_jobs import ExtensionJob

UNKNOWN_CODE = "host.reply_lost"
UNKNOWN_MESSAGE = "The observer call ended without a checked result, so its outcome is not known."
READ_ONLY_CODE = "host.read_only"
READ_ONLY_MESSAGE = "The host is read-only, so the write observer did not run."
CHAIN_LIMIT_CODE = "host.observer_chain_limit"
CHAIN_LIMIT_MESSAGE = "The trigger has too many observer steps behind it, so the observer did not run."
REMOVED_CODE = "host.observer_removed"
REMOVED_MESSAGE = "The active package no longer declares an observer, so the job did not run."
NOT_SELECTED_CODE = "host.observer_not_selected"
NOT_SELECTED_MESSAGE = "The active observer no longer selects this job's scope or fact, so the job did not run."
OBSERVER_CHAIN_LIMIT = 8


def run_observer_job(stores: ObserverStores, context: ObserverJobContext, accepted: ExtensionJob) -> ExtensionJob:
    """Check the host policy and the cause chain, then run one accepted observer job.

    A package that is not active can return with its observer, so its job waits.
    An active package that no longer declares the observer, or whose observer no
    longer selects the job, cannot run the job. A stored request that is not
    valid cannot run either. Such a job fails; otherwise the engine would submit
    it again after every batch.

    Returns:
        The stored job after its final state, or the accepted job when its package is not active.

    """
    selected = _selected_run(context, accepted)
    if selected is None:
        return accepted
    if isinstance(selected, Diagnostic):
        return job_states.settle(stores.jobs, accepted, JobState.FAILED, diagnostic=selected)
    package, request = selected
    refused = _refusal(stores, context, package, request)
    if refused is not None:
        return job_states.settle(stores.jobs, accepted, JobState.FAILED, diagnostic=refused)
    return execute_observer_job(stores, ObserverRun(package, context.manager_id), accepted, request, context.health)


def _selected_run(
    context: ObserverJobContext, accepted: ExtensionJob,
) -> tuple[observer_packages.ObserverPackage, ObservationJobRequest] | Diagnostic | None:
    try:
        package = observer_packages.observer_package(context.packages, accepted.owner)
    except observer_packages.ObserverNotFoundError:
        if accepted.owner not in registry_package.active_owners(context.packages):
            return None
        return Diagnostic(code=REMOVED_CODE, message=REMOVED_MESSAGE)
    stored = stored_requests.stored_request(ObservationJobRequest, accepted)
    if stored is None:
        return stored_requests.INVALID_REQUEST
    request = observer_calls.current_request(package, stored, accepted.scope, accepted.job_id)
    if request is None:
        return Diagnostic(code=NOT_SELECTED_CODE, message=NOT_SELECTED_MESSAGE)
    return package, request


def _refusal(
    stores: ObserverStores,
    context: ObserverJobContext,
    package: observer_packages.ObserverPackage,
    request: ObservationJobRequest,
) -> Diagnostic | None:
    binding = request.binding
    if observer_selection(package.manifest, binding).effect == "write" and context.policy.read_only:
        return Diagnostic(code=READ_ONLY_CODE, message=READ_ONLY_MESSAGE)
    cause = CanonicalEventId(binding.event_id)
    if stores.observers.cause_depth(cause, binding.history_revision, OBSERVER_CHAIN_LIMIT) >= OBSERVER_CHAIN_LIMIT:
        return Diagnostic(code=CHAIN_LIMIT_CODE, message=CHAIN_LIMIT_MESSAGE)
    return None


def execute_observer_job(
    stores: ObserverStores,
    observer_run: ObserverRun,
    accepted: ExtensionJob,
    request: ObservationJobRequest,
    health: PassHealth,
) -> ExtensionJob:
    """Claim one accepted job, run observe once, and settle its checked result.

    A request from an older runtime or settings revision was rebuilt for the
    current ones. The claim stores the request that runs. A call that ends
    with no checked result counts as a failure of the extension; a hung
    observer is then disabled at the failure limit.

    Returns:
        The stored job after its final state, or the current job when another run claimed it.

    """
    package = observer_run.package
    running = job_states.claim(stores.jobs, job_states.run_claim(accepted, request))
    if running is None:
        return job_states.current(stores.jobs, accepted)
    try:
        job_result = observer_calls.checked_result(package, request.binding, package.observer.observe(request))
    except Exception:  # noqa: BLE001 -- A lost or invalid reply may follow an external write.
        health.failed(package.extension_id)
        lost = Diagnostic(code=UNKNOWN_CODE, message=UNKNOWN_MESSAGE)
        return job_states.settle(stores.jobs, running, JobState.OUTCOME_UNKNOWN, diagnostic=lost)
    health.succeeded(package.extension_id)
    return job_settlement.settle_result(stores, observer_run.owner, running, job_result)
