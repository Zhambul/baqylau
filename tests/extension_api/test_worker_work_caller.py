# Copyright (c) 2026 Zhambyl Yermagambet
"""In the worker, program and model calls wait for the host work that the package declares."""

from baqylau_extension_api.manifest.processes import MAX_PROCESS_SECONDS, ProcessDeclaration
from baqylau_extension_api.runtime import process_access, worker, worker_services
from baqylau_extension_api.runtime.worker_models import WorkerLoadRequest

from tests.extension_api import operation_samples, rpc_doubles, service_samples


def test_program_calls_use_the_work_caller() -> None:
    """Program and model calls get the caller with the longer deadline; other host calls do not."""
    manifest = operation_samples.manifest()
    working = manifest.model_copy(update={"contributions": manifest.contributions.model_copy(update={
        "processes": (ProcessDeclaration(name="program", executable="program"),), "uses_inference": True,
    })})
    caller, work_caller = rpc_doubles.Caller(), rpc_doubles.Caller()

    services = worker_services.worker_services(
        WorkerLoadRequest(manifest=working, environment=service_samples.environment(operation_samples.OWNER)),
        caller,
        work_caller,
    )

    assert isinstance(services.processes, process_access.RemoteProcessService)
    assert isinstance(services.inference, process_access.RemoteInferenceService)
    assert (services.processes.caller, services.inference.caller) == (work_caller, work_caller)


def test_channel_waits_for_the_longest_program() -> None:
    """The worker channel stops no call before the slowest program that a package can declare."""
    assert worker.CHANNEL_SECONDS >= worker.REQUEST_SECONDS + MAX_PROCESS_SECONDS
