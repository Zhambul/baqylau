# Copyright (c) 2026 Zhambyl Yermagambet
"""Let a command or observer call wait for the slowest host work that its package declares."""

from baqylau_extension_api.manifest.processes import MODEL_CALL_SECONDS, ProcessDeclaration
from baqylau_extension_api.runtime import commands, observers, queries

from extensions.impl.process import capabilities
from extensions.impl.process.selection import ProxySelection
from extensions.models.workers import WorkerPolicy
from inference.options import DEFAULT_TIMEOUT_SECONDS
from tests.extension_api import operation_samples, rpc_doubles

PROGRAM_SECONDS = 120.0


def test_job_deadline_adds_declared_work() -> None:
    """A package with no host work keeps the call deadline; the slowest program or model call adds to it."""
    plain = operation_samples.manifest()
    program = ProcessDeclaration(name="program", executable="program", max_seconds=PROGRAM_SECONDS)
    working = plain.model_copy(update={"contributions": plain.contributions.model_copy(update={
        "processes": (program,), "uses_inference": True,
    })})
    policy = WorkerPolicy()

    assert policy.job_seconds(plain) == policy.request_seconds
    assert policy.job_seconds(working) == policy.request_seconds + PROGRAM_SECONDS
    assert DEFAULT_TIMEOUT_SECONDS < MODEL_CALL_SECONDS


def test_job_proxies_use_the_job_caller() -> None:
    """On the host, command and observer proxies get the caller with the job deadline; queries do not."""
    caller = rpc_doubles.Caller()
    pure_caller = rpc_doubles.Caller()
    job_caller = rpc_doubles.Caller()

    selected = capabilities.process_capabilities(
        ProxySelection(("commands", "observer", "queries"), caller, pure_caller, job_caller),
    )

    assert isinstance(selected.commands, commands.RemoteCommands)
    assert isinstance(selected.observer, observers.RemoteObserver)
    assert isinstance(selected.queries, queries.RemoteQueries)
    assert (selected.commands.caller, selected.observer.caller, selected.queries.caller) == (
        job_caller, job_caller, caller,
    )
