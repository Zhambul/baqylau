# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the plan state that a Codex plan decision applied."""

from pathlib import Path

import pytest

from domain import ids as domain_ids
from domain.outcomes import PlanState
from harness.impl.codex.controls import plandialog
from harness.impl.codex.controls.controller_plans import DecidePlanHandler
from harness.models import controls as control_models
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import control_state_values, support_controls

ATTENTION_ID = domain_ids.AttentionId("plan-one")
APPROVE_ROW = plandialog.PlanOption("1", "Yes, implement this plan")


@pytest.mark.parametrize(
    ("decision", "state"),
    [("dismiss", PlanState.CHANGES_REQUESTED), (APPROVE_ROW.digit, PlanState.APPROVED)],
)
def test_codex_plan_decision_names_its_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, decision: str, state: PlanState,
) -> None:
    """Name "No, stay in Plan mode" as changes requested.

    Codex keeps the plan open and the model goes on with it. It is not a
    rejection, and the rollout gives the same state.
    """
    monkeypatch.setattr(plandialog, "dismiss", lambda *_args: plandialog.PlanOutcome.DISMISSED)
    monkeypatch.setattr(plandialog, "options", lambda *_args: [APPROVE_ROW])
    monkeypatch.setattr(plandialog, "decide", lambda *_args: plandialog.PlanOutcome.DECIDED)
    session = Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        str(tmp_path / "rollout.jsonl"),
        str(tmp_path),
    )

    outcome = DecidePlanHandler()(
        control_models.DecidePlan(session.session_id, control_state_values.PRIMARY_REQUEST, ATTENTION_ID, decision),
        support_controls.control_context(session, FakeTerminal().plugin()),
    )

    assert outcome == control_models.PlanDecisionResult(
        control_state_values.PRIMARY_REQUEST, control_models.ControlAcknowledgement.ACKNOWLEDGED, state=state,
    )
