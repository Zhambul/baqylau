# Copyright (c) 2026 Zhambyl Yermagambet
"""Run each job under a host call grant, so it can call the services of other extensions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.runtime.host_context import current_host_call_id

from api.extensions import command_service
from extensions.job_requests import JobKey
from tests import command_job_fixture as jobs_fixture, command_package_fixture as packages, job_executor_fixture

if TYPE_CHECKING:
    from baqylau_extension_api.models import command_results, commands

    from tests import sqlite_repository_dependencies as repository_dependencies


class GrantProbe(packages.FakeCommands):
    """Record the host call reference that each run sees."""

    def __init__(self) -> None:
        """Start with no runs."""
        super().__init__()
        self.call_ids: list[str | None] = []

    def execute(self, request: commands.CommandRequest) -> command_results.CommandSucceeded:
        """Record the host call reference, then succeed.

        Returns:
            A success with a document in the command result schema.

        """
        self.call_ids.append(current_host_call_id())
        return super().execute(request)


def test_command_job_has_a_host_call_grant(main: repository_dependencies.SqliteDatabase) -> None:
    """A command job has a root call grant, as a query has, so its peer service calls are not refused."""
    probe = GrantProbe()
    package = packages.a_package(probe)
    queued = command_service.accept_command(
        command_service.CommandDispatch((package,), jobs_fixture.job_store(main)),
        packages.OWNER, packages.COMMAND_ID, packages.SCOPE, packages.a_request(),
    )

    with job_executor_fixture.open_executor(packages.FakeRegistry((package,)), main) as executor:
        executor.submit(JobKey(queued.owner, queued.scope, queued.job_id))

    assert len(probe.call_ids) == 1
    assert probe.call_ids[0] is not None
