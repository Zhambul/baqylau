# Copyright (c) 2026 Zhambyl Yermagambet
"""Test control effect plan resolution."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain import (
    event_work,
    ids as domain_ids,
    outcomes,
)
from harness.impl.codex.canonical import translator_plan_events
from harness.impl.codex.canonical.translator_state_models import RecordSource
from harness.models import controls as control_models
from harness.models.raw_event_builders import (
    plan_resolution_phase,
)
from tests import (
    control_effect_entries as entries,
    control_effect_recording as recording,
    control_effect_values as control_values,
)

PLAN_ID = domain_ids.AttentionId("plan-one")


@pytest.mark.parametrize(
    ("decision", "feedback", "state"),
    [
        ("1", None, outcomes.PlanState.APPROVED),
        ("dismiss", None, outcomes.PlanState.REJECTED),
        ("dismiss", None, outcomes.PlanState.CHANGES_REQUESTED),
        ("feedback", "start with tests", outcomes.PlanState.CHANGES_REQUESTED),
    ],
)
def test_confirmed_plan_decision_becomes_one(
    decision: str,
    feedback: str | None,
    state: outcomes.PlanState,
) -> None:
    """Record the plan state and feedback that the harness applied, not a guess from the request."""
    attention_id = PLAN_ID
    control_fixture = recording.control_effect_fixture()
    pending = entries.pending_plan_entry(attention_id)
    request = control_models.DecidePlan(
        control_fixture.session.session_id,
        control_values.TEST_REQUEST_ID,
        attention_id,
        decision,
        feedback,
    )

    control_fixture.recorder.plan_decided(control_fixture.session, request, _applied(state, feedback), pending)

    event = control_fixture.translated_event()
    assert event.actor_id == control_values.TEST_ACTOR_ID
    assert event.turn_id == control_values.TEST_TURN_ID
    assert event.payload == event_work.PlanResolved(
        attention_id=attention_id, state=state, feedback=feedback, edited=False,
    )


def test_codex_keep_planning_matches_rollout() -> None:
    """Give a web "keep planning" answer the identity of the rollout resolution.

    Codex stays in plan mode, and the rollout translator resolves the plan as
    changes requested when the next turn starts. Before, the dashboard
    recorded "rejected", so one plan got two resolutions.
    """
    control_fixture = recording.control_effect_fixture()
    control_fixture.recorder.plan_decided(
        control_fixture.session,
        control_models.DecidePlan(
            control_fixture.session.session_id, control_values.TEST_REQUEST_ID, PLAN_ID, "dismiss",
        ),
        _applied(outcomes.PlanState.CHANGES_REQUESTED),
        entries.pending_plan_entry(PLAN_ID),
    )
    rollout_source = RecordSource(
        replace(control_fixture.raw_events.events[0], source_type="rollout"), "rollout", None, PLAN_ID, None,
    )

    rollout_event = translator_plan_events.plan_resolved_event(
        rollout_source, PLAN_ID, translator_plan_events.PLAN_MODE,
    )

    assert rollout_event.event_id == control_fixture.translated_event().event_id


def test_plan_feedback_is_newer_revision() -> None:
    """Verify plan feedback is a newer revision than a generic rejection."""
    attention_id = PLAN_ID
    generic = event_work.PlanResolved(
        attention_id=attention_id, state=outcomes.PlanState.REJECTED, feedback=None, edited=False,
    )
    feedback = event_work.PlanResolved(
        attention_id=attention_id,
        state=outcomes.PlanState.CHANGES_REQUESTED,
        feedback="start with tests",
        edited=False,
    )

    assert plan_resolution_phase(generic) != plan_resolution_phase(feedback)


def _applied(state: outcomes.PlanState, feedback: str | None = None) -> control_models.PlanDecisionResult:
    return control_models.PlanDecisionResult(
        control_values.TEST_REQUEST_ID, control_models.ControlAcknowledgement.ACKNOWLEDGED,
        state=state, feedback=feedback,
    )
