# Copyright (c) 2026 Zhambyl Yermagambet
"""Store the state changes of one durable job from its exact revision."""

from dataclasses import replace
from typing import Literal

from baqylau_extension_api.models.commands import CommandRequest
from baqylau_extension_api.models.documents import Diagnostic
from baqylau_extension_api.models.observer_jobs import ObservationJobRequest
from pydantic import BaseModel

from domain.extension_jobs import JobState
from extensions.job_requests import JobKey
from repository.contract.extension_jobs import ExtensionJob, ExtensionJobRepository, JobStateChange

FAILED_RUN = Diagnostic(
    code="host.result_not_stored",
    message="The job ran, but the host could not store its result, so its outcome is not known.",
)


def state_change(
    job: ExtensionJob,
    state: JobState,
    *,
    diagnostic: Diagnostic | None = None,
    job_result: BaseModel | None = None,
) -> JobStateChange:
    """Name one change from the job's stored revision.

    Returns:
        The change with the encoded result and diagnostic.

    """
    return JobStateChange(
        owner=job.owner, scope=job.scope, job_id=job.job_id, expected_revision=job.revision, state=state,
        result=None if job_result is None else job_result.model_dump_json(),
        diagnostic=None if diagnostic is None else diagnostic.model_dump_json(),
    )


def run_claim(job: ExtensionJob, request: CommandRequest | ObservationJobRequest) -> JobStateChange:
    """Name the claim to run, which stores the request and the binding that run.

    A request from an older runtime or settings revision was bound again for
    the current ones.

    Returns:
        The change to the running state.

    """
    return replace(
        state_change(job, JobState.RUNNING),
        binding=request.binding.model_dump_json(),
        request=request.model_dump_json(),
    )


def host_cancel(
    jobs: ExtensionJobRepository, job: ExtensionJob, diagnostic: Diagnostic,
) -> tuple[ExtensionJob, Literal["canceled", "not_running"] | None]:
    """Cancel a job that did not start, without a call; tell that a job that ended is not running.

    Only the capability can stop a running attempt, so a running job gets no
    answer here. A job that ended keeps its state and its result.

    Returns:
        The current job, and the host's answer or None for a running job.

    """
    current = job
    if job.state == JobState.ACCEPTED:
        current = settle(jobs, job, JobState.CANCELED, diagnostic=diagnostic)
        if current.state == JobState.CANCELED:
            return current, "canceled"
    return current, None if current.state == JobState.RUNNING else "not_running"


def claim(jobs: ExtensionJobRepository, change: JobStateChange) -> ExtensionJob | None:
    """Store a claim to run.

    Returns:
        The running job, or None when another writer changed the job first.

    """
    try:
        return jobs.update_state(change)
    except ValueError:
        return None


def settle(
    jobs: ExtensionJobRepository,
    job: ExtensionJob,
    state: JobState,
    *,
    diagnostic: Diagnostic | None = None,
    job_result: BaseModel | None = None,
) -> ExtensionJob:
    """Store one final state from the job's exact revision.

    Returns:
        The stored job, or the current job when another writer changed it first.

    """
    stored = claim(jobs, state_change(job, state, diagnostic=diagnostic, job_result=job_result))
    return current(jobs, job) if stored is None else stored


def current(jobs: ExtensionJobRepository, job: ExtensionJob) -> ExtensionJob:
    """Read the stored job again after a lost revision race.

    Returns:
        The stored job, or the given job when it is not stored.

    """
    stored = jobs.read(job.owner, job.scope, job.job_id)
    return job if stored is None else stored


def stop_failed_run(jobs: ExtensionJobRepository, job_key: JobKey) -> None:
    """Mark the job of a failed run as outcome unknown when the run claimed it.

    A run can fail after its worker call, for example when the store is busy
    at the result write. Only an outcome-unknown job can be reconciled, and a
    job that stays running waits for the next daemon start. If this write
    fails too, that start recovers the job.
    """
    job = jobs.read(job_key.owner, job_key.scope, job_key.job_id)
    if job is not None and job.state == JobState.RUNNING:
        settle(jobs, job, JobState.OUTCOME_UNKNOWN, diagnostic=FAILED_RUN)
