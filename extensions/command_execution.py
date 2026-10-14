# Copyright (c) 2026 Zhambyl Yermagambet
"""Run one claimed command job and store its final state."""

from dataclasses import dataclass

from baqylau_extension_api.contracts.operations import ExtensionCommands
from baqylau_extension_api.models.command_results import CommandResult
from baqylau_extension_api.models.commands import CommandRequest
from baqylau_extension_api.models.documents import Diagnostic
from baqylau_extension_api.operations import command_results
from baqylau_extension_api.schemas import SchemaSet

from domain.extension_jobs import JobState
from extensions import command_packages, job_settlement, job_states
from extensions.observer_models import JobHost, ResultOwner
from extensions.registry_package import RegistryPackage
from repository.contract.extension_jobs import ExtensionJob

UNKNOWN_CODE = "host.reply_lost"
UNKNOWN_MESSAGE = "The command call ended without a checked result, so its outcome is not known."


@dataclass(frozen=True)
class CommandRun:
    """Keep the command capability, request, and package schemas together."""

    capability: ExtensionCommands
    request: CommandRequest
    package: RegistryPackage
    schemas: SchemaSet


def execute(host: JobHost, accepted: ExtensionJob, command_run: CommandRun) -> ExtensionJob:
    """Claim the accepted job, call the capability once, and store the checked result with its observations.

    A call that ends with no checked result counts as a failure of the
    extension, so a hung command is disabled at the failure limit.

    Returns:
        The stored job after its final state, or the current job when another worker claimed it.

    """
    jobs = host.stores.jobs
    running = job_states.claim(jobs, job_states.run_claim(accepted, command_run.request))
    if running is None:
        return job_states.current(jobs, accepted)
    owner = result_owner(command_run.package, host.manager_id)
    try:
        checked = checked_result(command_run, command_run.capability.execute(command_run.request))
    except Exception:  # noqa: BLE001 -- A lost or invalid reply may follow an external write.
        host.health.failed(owner.extension_id)
        lost = Diagnostic(code=UNKNOWN_CODE, message=UNKNOWN_MESSAGE)
        return job_states.settle(jobs, running, JobState.OUTCOME_UNKNOWN, diagnostic=lost)
    host.health.succeeded(owner.extension_id)
    return job_settlement.settle_result(host.stores, owner, running, checked)


def result_owner(package: RegistryPackage, manager_id: str | None) -> ResultOwner:
    """Name the package runtime and the manager that a command result belongs to.

    Returns:
        The owner of the result and of its new observations.

    """
    return ResultOwner(package.manifest.extension_id, command_packages.runtime_revision(package), manager_id)


def checked_result(command_run: CommandRun, reply: CommandResult) -> CommandResult:
    """Check one capability reply against the attempt's binding and the package schemas.

    Returns:
        The checked result.

    """
    checked = command_results.validate_command_response(command_run.request.binding, reply)
    command_results.validate_command_documents(command_run.package.manifest, command_run.schemas, checked)
    return checked
