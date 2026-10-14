# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the plan state and feedback that a Claude plan decision applied."""

from pathlib import Path

import pytest

from domain import ids as domain_ids
from domain.outcomes import PlanState
from harness.impl.claude_code.controls import plan_feedback, plandialog
from harness.impl.claude_code.controls.controller_plans import EMPTY_FEEDBACK_REASON, DecidePlanHandler
from harness.impl.claude_code.controls.plan_models import Option
from harness.models import controls as control_models
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import control_state_values, support_controls

ATTENTION_ID = domain_ids.AttentionId("plan-one")
ROWS = (
    Option("1", "Yes, clear context (23% used) and bypass permissions", feedback=False),
    Option("2", "Yes, and bypass permissions", feedback=False),
    Option("3", "No, refine with Ultraplan in a cloud session", feedback=False),
    Option("4", "Tell Claude what to change", feedback=True),
)


class _SentText:
    """Keep the feedback text that reaches the dialog."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, _driver: object, _window: object, text: str, *_arguments: object) -> None:
        """Keep one text."""
        self.texts.append(text)


def _decide(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, decision: str, feedback: str | None = None,
) -> tuple[control_models.ControlOutcome, list[str]]:
    sent = _SentText()
    monkeypatch.setattr(plandialog, "options", lambda *_args: list(ROWS))
    monkeypatch.setattr(plandialog, "decide", lambda *_args: None)
    monkeypatch.setattr(plandialog, "dismiss", lambda *_args: None)
    monkeypatch.setattr(plan_feedback, "select_row", lambda *_args: None)
    monkeypatch.setattr(plan_feedback, "send_text", sent.send)
    session = Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        str(tmp_path / "session.jsonl"),
        str(tmp_path),
    )
    outcome = DecidePlanHandler()(
        control_models.DecidePlan(
            session.session_id, control_state_values.PRIMARY_REQUEST, ATTENTION_ID, decision, feedback,
        ),
        support_controls.control_context(session, FakeTerminal().plugin()),
    )
    return outcome, sent.texts


def _applied(state: PlanState, feedback: str | None = None) -> control_models.PlanDecisionResult:
    return control_models.PlanDecisionResult(
        control_state_values.PRIMARY_REQUEST,
        control_models.ControlAcknowledgement.ACKNOWLEDGED,
        state=state,
        feedback=feedback,
    )


def test_plan_feedback_names_the_typed_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Name the one-line feedback that the dialog got, not the text of the request.

    The transcript repeats the text that the dialog got. Before, the control
    recorded the request text, so feedback with a new line gave one plan two
    resolutions.
    """
    outcome, sent = _decide(monkeypatch, tmp_path, "feedback", "Start with the tests.\nThen  add the docs. ")

    assert sent == ["Start with the tests. Then add the docs."]
    assert outcome == _applied(PlanState.CHANGES_REQUESTED, "Start with the tests. Then add the docs.")


@pytest.mark.parametrize(
    ("decision", "state"),
    [("1", PlanState.REJECTED), ("2", PlanState.APPROVED), ("dismiss", PlanState.REJECTED)],
    ids=["clear-context", "keep-context", "dismiss"],
)
def test_plan_row_names_the_transcript_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, decision: str, state: PlanState,
) -> None:
    """Name the state that the transcript gives for the chosen row.

    A "clear context" row starts a new conversation with the plan, and Claude
    Code answers the plan call with a plain rejection. The transcript then
    resolves the plan as rejected. Before, the control said approved, so one
    plan got two resolutions.
    """
    outcome, _sent = _decide(monkeypatch, tmp_path, decision)

    assert outcome == _applied(state)


def test_plan_row_with_native_text_has_no_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Name no plan state for a row that Claude Code answers with its own text.

    Claude Code answers "No, refine with Ultraplan in a cloud session" with a
    rejection and its own long feedback text. Only the transcript has that
    text, so the control writes no plan fact and the transcript writes the one
    resolution. Before, the control said approved.
    """
    outcome, _sent = _decide(monkeypatch, tmp_path, "3")

    assert outcome == control_models.ControlResult(
        control_state_values.PRIMARY_REQUEST, control_models.ControlAcknowledgement.ACKNOWLEDGED,
    )


def test_empty_plan_feedback_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Refuse empty feedback before any key, so the plan stays open.

    Before, the control pressed no key but answered "indeterminate" (HTTP 202).
    """
    outcome, sent = _decide(monkeypatch, tmp_path, "4", " \n ")

    assert sent == []
    assert outcome == control_models.ControlResult(
        control_state_values.PRIMARY_REQUEST, control_models.ControlAcknowledgement.REJECTED, EMPTY_FEEDBACK_REASON,
    )
