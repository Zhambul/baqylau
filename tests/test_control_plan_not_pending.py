# Copyright (c) 2026 Zhambyl Yermagambet
"""Refuse a plan decision when the named plan is not pending."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest

from domain import ids as domain_ids, outcomes
from harness.models import controls as control_models
from harness.services import controls as control_services
from tests import (
    control_effect_entries as entries,
    control_effect_sessions as control_sessions,
    control_effect_stores as stores,
    control_effect_values as control_values,
)

if TYPE_CHECKING:
    from domain import entries as domain_entries
    from harness.contracts import plugin as plugin_contracts

READ_PLAN = domain_ids.AttentionId("plan-a")
NEWER_PLAN = domain_ids.AttentionId("plan-b")


@pytest.mark.parametrize(
    ("pending", "executed"),
    [
        # The person resolved the plan in the terminal.
        ((), False),
        # The person gave feedback in the terminal, and the dialog now shows a newer plan.
        ((entries.pending_plan_entry(NEWER_PLAN),), False),
        ((entries.pending_plan_entry(READ_PLAN),), True),
    ],
)
def test_decision_needs_its_plan_pending(
    pending: tuple[domain_entries.SessionEntry, ...],
    *,
    executed: bool,
) -> None:
    """Refuse a decision for a plan that is not pending, before the harness answers the dialog on the screen.

    The dialog on the screen can show a newer plan. "Yes" for the stale card
    would approve that plan, and the person did not read it.
    """
    controller = Mock()
    controller.execute.side_effect = lambda request, _context: control_models.PlanDecisionResult(
        request.request_id, control_models.ControlAcknowledgement.ACKNOWLEDGED, state=outcomes.PlanState.APPROVED,
    )
    dependencies = _dependencies(controller, pending)

    outcome = control_services.HarnessControlService(dependencies).decide_plan(
        control_models.DecidePlan(control_values.TEST_SESSION_ID, domain_ids.RequestId("web-1"), READ_PLAN, "1"),
    )

    assert controller.execute.called is executed
    assert dependencies.control_effect_recorder.plan_decided.called is executed
    if not executed:
        assert outcome == control_models.ControlResult(
            domain_ids.RequestId("web-1"),
            control_models.ControlAcknowledgement.REJECTED,
            control_services.PLAN_NOT_PENDING_REASON,
        )


def _dependencies(controller: Mock, pending: tuple[domain_entries.SessionEntry, ...]) -> Mock:
    plugin = SimpleNamespace(controller=controller)
    session = replace(
        control_sessions.claude_session("/test-data/transcript.jsonl"),
        terminal_window_id=domain_ids.WindowId("7"),
        plugin=cast("plugin_contracts.HarnessPlugin", plugin),
    )
    dependencies = Mock()
    dependencies.session_repository = stores.Sessions(session)
    dependencies.terminal_adapter.window_for_session.return_value = domain_ids.WindowId("7")
    dependencies.session_data_repository.read.return_value = None
    dependencies.session_data_repository.pending_attention.return_value = pending
    return dependencies
