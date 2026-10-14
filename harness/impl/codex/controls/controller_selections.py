# Copyright (c) 2026 Zhambyl Yermagambet
"""Own Codex control selections."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.contract import ControlHandler
from harness.impl.codex.controls import backtrack, composer, composer_state, modeldialog, modeldialog_steps
from harness.impl.codex.controls.controller_results import error_detail
from harness.impl.codex.controls.controller_values import SESSION_NOT_LIVE_REASON
from harness.models import controls as control_models
from harness.services.composer import ComposerRestoreError, with_preserved_draft
from harness.services.terminal_driver import TerminalDriver

if TYPE_CHECKING:
    from domain.ids import RequestId
    from harness.impl.codex.continuity import RewindContinuity

PICKER_BLOCKED_REASON = "the Codex composer is not visible, so the model picker was not opened"


class ApplyRewindHandler(ControlHandler):
    """Represent apply rewind handler."""

    def __init__(self, rewind_continuity: RewindContinuity) -> None:
        """Initialize the object."""
        self._rewind_continuity = rewind_continuity

    def __call__(
        self, request: control_models.ControlRequest, control_context: control_models.ControlContext,
    ) -> control_models.RewindResult:
        """Handle an apply-rewind request.

        Returns:
            The rewind result.

        Raises:
            TypeError: If an input has an invalid type.

        """
        if not isinstance(request, control_models.ApplyRewind):
            msg = "apply_rewind handler requires ApplyRewind"
            raise TypeError(msg)
        if request.mode != "conversation":
            return control_models.RewindResult(
                request.request_id,
                control_models.ControlAcknowledgement.REJECTED,
                "Codex supports conversation rewind only",
            )
        window_id = control_context.terminal_window_id
        if window_id is None:
            return control_models.RewindResult(
                request.request_id,
                control_models.ControlAcknowledgement.REJECTED,
                SESSION_NOT_LIVE_REASON,
            )
        try:
            backtrack.drive(
                TerminalDriver(control_context.terminal),
                window_id,
                request.target_text,
                newer_prompt_count=request.newer_prompt_count,
            )
        except backtrack.BacktrackError as error:
            return control_models.RewindResult(
                request.request_id,
                control_models.ControlAcknowledgement.INDETERMINATE,
                error_detail(error),
            )
        self._rewind_continuity.expect(request.session_id, window_id)
        return control_models.RewindResult(
            request.request_id,
            control_models.ControlAcknowledgement.ACKNOWLEDGED,
            restored_text=request.target_text,
        )


class SelectModelHandler(ControlHandler):
    """Represent select model handler."""

    def __call__(
        self, request: control_models.ControlRequest, control_context: control_models.ControlContext,
    ) -> control_models.ControlResult:
        """Handle a model-selection request.

        Returns:
            The control result.

        Raises:
            TypeError: If an input has an invalid type.

        """
        if not isinstance(request, control_models.SelectModel):
            msg = "select_model handler requires SelectModel"
            raise TypeError(msg)
        return _select(request.request_id, control_context, model=request.model, effort=control_context.current_effort)


class SelectEffortHandler(ControlHandler):
    """Represent select effort handler."""

    def __call__(
        self, request: control_models.ControlRequest, control_context: control_models.ControlContext,
    ) -> control_models.ControlResult:
        """Handle an effort-selection request.

        Returns:
            The control result.

        Raises:
            TypeError: If an input has an invalid type.

        """
        if not isinstance(request, control_models.SelectEffort):
            msg = "select_effort handler requires SelectEffort"
            raise TypeError(msg)
        return _select(request.request_id, control_context, effort=request.effort)


def _select(
    request_id: RequestId,
    control_context: control_models.ControlContext,
    *,
    model: str = "",
    effort: str | None = "",
) -> control_models.ControlResult:
    """Drive the model picker and keep the terminal draft.

    The picker opens with a paste of /model and Enter. A draft in the composer
    would join that text, and Codex would submit both as a prompt. In a
    dialog, Enter would select a row of the dialog.

    Returns:
        The control result.

    """
    window_id = control_context.terminal_window_id
    if window_id is None:
        return control_models.ControlResult(
            request_id, control_models.ControlAcknowledgement.REJECTED, SESSION_NOT_LIVE_REASON,
        )
    driver = TerminalDriver(control_context.terminal)
    if not composer_state.visible(driver.read_text(window_id)):
        return control_models.ControlResult(
            request_id, control_models.ControlAcknowledgement.REJECTED, PICKER_BLOCKED_REASON,
        )
    try:
        with_preserved_draft(
            composer.CodexComposer(),
            driver,
            window_id,
            lambda: modeldialog.set_model_effort(driver, window_id, model=model, effort=effort),
        )
    except (modeldialog_steps.CodexModelError, ComposerRestoreError) as error:
        return control_models.ControlResult(
            request_id, control_models.ControlAcknowledgement.INDETERMINATE, str(error),
        )
    return control_models.ControlResult(request_id, control_models.ControlAcknowledgement.ACKNOWLEDGED)
