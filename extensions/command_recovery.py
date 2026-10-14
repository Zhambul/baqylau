# Copyright (c) 2026 Zhambyl Yermagambet
"""Stop or reconcile one stored command job without a second command call."""

from baqylau_extension_api.models.commands import (
    CommandBinding,
    CommandCancelRequest,
    CommandCancelResult,
    CommandReconcileRequest,
    CommandRequest,
)
from baqylau_extension_api.models.documents import Diagnostic, EncodedDocument
from baqylau_extension_api.operations import command_results, commands as command_operations
from baqylau_extension_api.schemas import SchemaSet

from domain.extension_jobs import JobState
from extensions.command_execution import CommandRun, checked_result, result_owner
from extensions.command_packages import command_package, current_binding, current_request
from extensions.job_settlement import settle_result
from extensions.job_states import host_cancel, settle
from extensions.observer_models import ObserverStores
from extensions.registry_package import RegistryPackage
from repository.contract.extension_jobs import ExtensionJob, ExtensionJobRepository

STOPPED_STATES = (JobState.CANCELED, JobState.OUTCOME_UNKNOWN)
CANCELED_BEFORE_START = Diagnostic(
    code="host.canceled_before_start", message="The job was canceled before it started, so the command did not run.",
)


def cancel_command_job(
    packages: tuple[RegistryPackage, ...], jobs: ExtensionJobRepository, job: ExtensionJob, reason: str,
) -> tuple[ExtensionJob, CommandCancelResult]:
    """Stop one job; only a running attempt gets a cancel call, and only a proven stop is stored.

    The host cancels a job that did not start. A job that ended keeps its
    state and its result.

    Returns:
        The stored job and the checked acknowledgment.

    """
    current, answer = host_cancel(jobs, job, CANCELED_BEFORE_START)
    if answer is None:
        return _cancel_running(packages, jobs, current, reason)
    return current, CommandCancelResult(binding=CommandBinding.model_validate_json(current.binding), status=answer)


def _cancel_running(
    packages: tuple[RegistryPackage, ...], jobs: ExtensionJobRepository, job: ExtensionJob, reason: str,
) -> tuple[ExtensionJob, CommandCancelResult]:
    package, capability = command_package(packages, job.owner)
    binding = current_binding(package, CommandBinding.model_validate_json(job.binding))
    checked = command_operations.validate_cancel_request(package.manifest, CommandCancelRequest(
        binding=binding, reason=reason,
    ))
    cancel_result = command_results.validate_cancel_response(checked, capability.cancel(checked))
    if cancel_result.status not in STOPPED_STATES:
        return job, cancel_result
    return settle(jobs, job, JobState(cancel_result.status), diagnostic=cancel_result.diagnostic), cancel_result


def reconcile_command_job(
    packages: tuple[RegistryPackage, ...],
    stores: ObserverStores,
    job: ExtensionJob,
    receipt: EncodedDocument | None,
    manager_id: str | None,
) -> ExtensionJob:
    """Inspect an uncertain command result without repeating the command, and store it with its observations.

    Only a job whose outcome is not known is inspected. Any other job is
    returned as it is stored, so a queued job still runs.

    Returns:
        The stored job after the reconciled outcome.

    """
    if job.state != JobState.OUTCOME_UNKNOWN:
        return job
    package, capability = command_package(packages, job.owner)
    command_run = CommandRun(
        capability=capability,
        request=current_request(package, CommandRequest.model_validate_json(job.request)),
        package=package,
        schemas=SchemaSet(package.manifest.schemas),
    )
    checked = command_operations.validate_reconcile_request(
        package.manifest, command_run.schemas, CommandReconcileRequest(command=command_run.request, receipt=receipt),
    )
    command_result = checked_result(command_run, capability.reconcile(checked))
    return settle_result(stores, result_owner(package, manager_id), job, command_result)
