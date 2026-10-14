# Copyright (c) 2026 Zhambyl Yermagambet
"""Give each run of a session in no terminal window its own finish."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests import foundation_test_reactions

if TYPE_CHECKING:
    from tests import foundation_dependencies

FIRST_PROCESS_ID = 4194305
SECOND_PROCESS_ID = 4194306


def test_each_windowless_run_gets_its_own_finish(
    ignored_plugin: foundation_dependencies.engine.harness_contract.HarnessPlugin,
) -> None:
    """A session in no terminal window can run again, and its process names each run.

    Before, each run of such a session had the same finish, so the store kept
    only the first one, and the session did not finish after its second run.
    """
    first = foundation_test_reactions.finished_liveness_event(ignored_plugin, None, FIRST_PROCESS_ID)
    same_run = foundation_test_reactions.finished_liveness_event(ignored_plugin, None, FIRST_PROCESS_ID)
    second_run = foundation_test_reactions.finished_liveness_event(ignored_plugin, None, SECOND_PROCESS_ID)
    assert first.event_id == same_run.event_id
    assert second_run.event_id != first.event_id
