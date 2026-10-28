# Copyright (c) 2026 Zhambyl Yermagambet
"""Own Claude Code plan controls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.outcomes import PlanState
from harness.contract import ControlHandler
from harness.impl.claude_code.controls import plan_screen, plandialog
from harness.impl.claude_code.controls.plan_models import Option, PlanError
from harness.models import controls as control_models
from harness.services.terminal_driver import TerminalDriver

if TYPE_CHECKING:
    from domain.ids import WindowId

SESSION_NOT_LIVE_REASON = "session is not live"
EMPTY_FEEDBACK_REASON = "the plan feedback is empty, so it was not sent"


class ReadPlanChoicesHandler(ControlHandler):
    """Read the available plan choices."""

    def __call__(
        self,
        request: control_models.ControlRequest,
        control_context: control_models.ControlContext,
    ) -> control_models.PlanChoicesResult:
        """Handle a plan-choice read request.

        Returns:
            The plan choices result.

        Raises:
            TypeError: If an input has an invalid type.

        """
        if not isinstance(request, control_models.ReadPlanChoices):
            msg = "read_plan_choices handler requires ReadPlanChoices"
            raise TypeError(msg)
        window_id = control_context.terminal_window_id
        if window_id is None:
            return control_models.PlanChoicesResult(
                request.request_id,
                control_models.ControlAcknowledgement.REJECTED,
                SESSION_NOT_LIVE_REASON,
            )
        try:
            rows = plandialog.options(TerminalDriver(control_context.terminal), window_id)
        except PlanError as error:
            return control_models.PlanChoicesResult(
                request.request_id,
                control_models.ControlAcknowledgement.INDETERMINATE,
                str(error),
            )
        return control_models.PlanChoicesResult(
            request.request_id,
            control_models.ControlAcknowledgement.ACKNOWLEDGED,
            choices=_control_plan_choices(rows),
        )


def _control_plan_choices(rows: list[Option]) -> tuple[control_models.PlanChoice, ...]:
    choices: list[control_models.PlanChoice] = [
        control_models.PlanChoice(row.digit, row.label, row.feedback) for row in rows
    ]
    return tuple(choices)


class DecidePlanHandler(ControlHandler):
    """Apply a plan decision."""

    def __call__(
        self,
        request: control_models.ControlRequest,
        control_context: control_models.ControlContext,
    ) -> control_models.ControlResult:
        """Handle a plan-decision request.

        Returns:
            The control result.

        Raises:
            TypeError: If an input has an invalid type.

        """
        if not isinstance(request, control_models.DecidePlan):
            msg = "decide_plan handler requires DecidePlan"
            raise TypeError(msg)
        window_id = control_context.terminal_window_id
        if window_id is None:
            return control_models.ControlResult(
                request.request_id,
                control_models.ControlAcknowledgement.REJECTED,
                SESSION_NOT_LIVE_REASON,
            )
        driver = TerminalDriver(control_context.terminal)
        return _decide_plan_result(request, driver, window_id)


def _decide_plan_result(
    request: control_models.DecidePlan,
    terminal_driver: TerminalDriver,
    window_id: WindowId,
) -> control_models.ControlResult:
    if request.feedback is not None and not request.feedback.strip():
        # No key was pressed, so the plan stays open and the person can answer again.
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, EMPTY_FEEDBACK_REASON,
        )
    try:
        return _apply_plan_decision(request, terminal_driver, window_id)
    except PlanError as error:
        return control_models.ControlResult(
            request.request_id,
            control_models.ControlAcknowledgement.INDETERMINATE,
            str(error),
        )


def _apply_plan_decision(
    request: control_models.DecidePlan,
    terminal_driver: TerminalDriver,
    window_id: WindowId,
) -> control_models.ControlResult:
    # The options come first, because their read waits for the dialog.
    rows = plandialog.options(terminal_driver, window_id)
    # Report only a state and feedback that the transcript gives too, so the
    # control and the transcript write one resolution.
    if request.feedback is not None:
        # The dialog gets the feedback as one line, and the transcript repeats it.
        sent = plandialog.feedback(terminal_driver, window_id, request.feedback)
        return _applied(request, PlanState.CHANGES_REQUESTED, sent.feedback)
    if request.decision == "dismiss":
        # Escape rejects the plan, and the transcript records it so.
        plandialog.dismiss(terminal_driver, window_id)
        return _applied(request, PlanState.REJECTED)
    row = next((row for row in rows if row.digit == request.decision), None)
    if row is None:
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, "unknown plan decision",
        )
    plandialog.decide(terminal_driver, window_id, row.digit, row.label)
    state = _decision_state(row.label)
    if state is None:
        # Claude Code answers this row with its own text, so only the
        # transcript writes the resolution.
        return control_models.ControlResult(request.request_id, control_models.ControlAcknowledgement.ACKNOWLEDGED)
    return _applied(request, state)


def _decision_state(label: str) -> PlanState | None:
    """Return the plan state that the transcript records for a chosen row.

    With `showClearContextOnPlanAccept`, a "Yes, clear context" row starts a
    new conversation with the plan, and Claude Code 2.1.299 answers the plan
    call with a plain rejection. Each other "Yes" row approves the plan. For
    another row, for example "No, refine with Ultraplan in a cloud session",
    Claude Code answers with its own feedback text.

    Returns:
        The plan state, or None when only the transcript knows it.

    """
    if label.startswith(plan_screen.CLEAR_CONTEXT_LABEL):
        return PlanState.REJECTED
    if label.startswith(plan_screen.APPROVAL_LABEL):
        return PlanState.APPROVED
    return None


def _applied(
    request: control_models.DecidePlan, plan_state: PlanState, feedback: str | None = None,
) -> control_models.PlanDecisionResult:
    return control_models.PlanDecisionResult(
        request.request_id, control_models.ControlAcknowledgement.ACKNOWLEDGED, state=plan_state, feedback=feedback,
    )
