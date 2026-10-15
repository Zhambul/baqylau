# Copyright (c) 2026 Zhambyl Yermagambet
"""Define Claude Code control values."""

from harness.models import controls as control_models

NATIVE_TEXT_CONFIRM_TIMEOUT_SECONDS = 10.0
NATIVE_TEXT_CONFIRM_POLL_SECONDS = 0.05
NATIVE_TEXT_QUEUED = "queued"
NATIVE_TEXT_SENT = "sent"
SESSION_NOT_LIVE_REASON = "session is not live"
NATIVE_TITLE_CONFIRM_TIMEOUT_SECONDS = 30.0


def control_result(
    request: control_models.ControlRequest,
    *,
    succeeded: bool,
    reason: str,
) -> control_models.ControlResult:
    """Build the result for a terminal action.

    Returns:
        An acknowledged result on success, or the failure reason.

    """
    return control_models.ControlResult(
        request.request_id,
        control_models.ControlAcknowledgement.ACKNOWLEDGED
        if succeeded
        else control_models.ControlAcknowledgement.INDETERMINATE,
        None if succeeded else reason,
    )
