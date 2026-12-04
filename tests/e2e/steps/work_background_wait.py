# Copyright (c) 2026 Zhambyl Yermagambet
"""Steps that check the lead while the background job of its worker runs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_bdd import parsers, then

from tests.e2e.steps.shell_background import running_shell_ids

if TYPE_CHECKING:
    from sdk.client import BaqylauClient
    from sdk.state import SessionSnapshot
    from tests.e2e.testkit.policy import WaitPolicy
    from tests.e2e.testkit.references import ShellRef, Shells


@then(parsers.parse('the lead waits in the background until job "{job}" ends'))
def lead_waits_until_job_ends(client: BaqylauClient, shells: Shells, wait_policy: WaitPolicy, job: str) -> None:
    """Check that the lead does not wait for a person while the job of its worker runs."""
    reference = shells.get(job)
    client.sessions.watch(reference.session).wait(
        f"job {job!r} to end while the lead waits in the background",
        lambda snapshot: _job_ended_while_lead_waits(snapshot, reference, job),
        timeout=wait_policy.background,
    )


def _job_ended_while_lead_waits(snapshot: SessionSnapshot, reference: ShellRef, job: str) -> bool | None:
    """Return true when the job ends and the lead did not wait for a person before.

    While the job of the worker runs, the assignment of the worker is open.
    So the lead waits for background work, and not for a person.

    Returns:
        True when the job ended, or None while it runs.

    Raises:
        AssertionError: If the lead waits for a person while the job runs.

    """
    if reference.shell_id not in running_shell_ids(snapshot):
        return True
    if snapshot.lead().status == "awaiting_response":
        msg = f"the lead waits for a person while job {job!r} of its worker runs"
        raise AssertionError(msg)
    return None
