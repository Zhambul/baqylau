# Copyright (c) 2026 Zhambyl Yermagambet
"""Give web feedback for a Claude plan the identity of the Claude resolution."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain import event_work, outcomes
from harness.impl.claude_code import ids as claude_ids
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.impl.claude_code.controls import plan_feedback
from harness.models import controls as control_models, raw_events
from tests import (
    control_effect_entries as entries,
    control_effect_recording as recording,
    control_effect_sessions as sessions,
    control_effect_values as control_values,
)
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

PLAN_CALL = "toolu_01PlanCall"
ATTENTION_ID = claude_ids.attention_id_from_claude_code_call(claude_ids.ClaudeCodeCallId(PLAN_CALL))
REJECTION = "The user doesn't want to proceed with this tool use. To tell you how to proceed, the user said:\n"


@pytest.mark.parametrize(
    "feedback",
    ["Start with the tests.\nThen add the docs.", "Start with the tests. ", "Start with the tests."],
    ids=["two-lines", "trailing-space", "one-line"],
)
def test_web_feedback_has_the_claude_identity(feedback: str) -> None:
    """Record the feedback that the dialog got, so the plan has one resolution.

    The Claude dialog gets the feedback as one line, and Claude Code repeats
    that text after "the user said:". Before, the control recorded the text as
    the person typed it, so feedback with a new line gave one plan two
    resolutions.
    """
    typed = plan_feedback.normalize(feedback)
    control = recording.control_effect_fixture(session=sessions.claude_session("s.jsonl"))
    control.recorder.plan_decided(
        control.session,
        control_models.DecidePlan(
            control_values.TEST_SESSION_ID, control_values.TEST_REQUEST_ID, ATTENTION_ID, "feedback", feedback,
        ),
        control_models.PlanDecisionResult(
            control_values.TEST_REQUEST_ID,
            control_models.ControlAcknowledgement.ACKNOWLEDGED,
            state=outcomes.PlanState.CHANGES_REQUESTED,
            feedback=typed,
        ),
        entries.pending_plan_entry(ATTENTION_ID),
    )

    resolved = payloads(ClaudeCanonicalTranslator().translate(_failed_plan(typed)), event_work.PlanResolved)

    assert [fact.event_id for fact in resolved] == [control.translated_event().event_id]


def _failed_plan(typed: str) -> raw_events.RawEvent:
    hook = raw_event(
        {
            "hook_event_name": "PostToolUseFailure",
            "tool_use_id": PLAN_CALL,
            "tool_name": "ExitPlanMode",
            "tool_input": {},
            "tool_response": f"{REJECTION}{typed}",
        },
        harness=CLAUDE_CODE_HARNESS,
        source_type="hook",
        raw_event_id="plan-resolved",
    )
    return replace(hook, session_id=control_values.TEST_SESSION_ID, actor_id=control_values.TEST_ACTOR_ID)
