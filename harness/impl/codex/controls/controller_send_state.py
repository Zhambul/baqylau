# Copyright (c) 2026 Zhambyl Yermagambet
"""Own Codex control send state."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from harness.impl.codex import commands
from harness.impl.codex.controls import composer, composer_state
from harness.impl.codex.controls.controller_results import (
    RolloutPosition,
    control_result,
    error_detail,
    message_text,
    submit_text,
)
from harness.models import controls as control_models
from harness.services.terminal_driver import TerminalDriver

if TYPE_CHECKING:
    from domain.ids import WindowId

DIALOG_OPEN_REASON = "a Codex dialog waits for an answer, so the message was not sent"
SCREEN_UNREADABLE_REASON = "the Codex screen is not readable, so the message was not sent"
BUSY_COMMAND_REASON = (
    "Codex does not queue a slash command while it works, so the command was not sent. "
    "Send it again when the turn ends"
)


@dataclass(frozen=True)
class SendState:
    """Keep the terminal and source state for one text submission."""

    driver: TerminalDriver
    rewind_pending: bool
    source_positions: tuple[RolloutPosition, ...]
    submitted_message: str
    expected_message: str


def queue_active_message(
    request: control_models.SendText,
    control_context: control_models.ControlContext,
    configuration_directory: str,
) -> control_models.ControlResult | control_models.MessageDeliveryResult:
    """Submit a message while the session is active.

    A dialog can wait in the open turn, for example a command approval or a
    question. Enter then selects a row of the dialog, so the message goes only
    to a visible composer. The browser composer shows the terminal draft, so
    the message replaces the draft, as an idle send does. Codex does not queue
    a slash command: it runs it at once or refuses it, and it writes no prompt
    record. So a queue fact for it stays for ever, and the control refuses it.
    A message that starts with a path is a prompt, so Codex queues it.

    Returns:
        A queued delivery result on success, or a rejected control result.

    """
    refusal = (
        BUSY_COMMAND_REASON if _slash_command(request, configuration_directory) else _queue_refusal(control_context)
    )
    if refusal is not None:
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, refusal,
        )
    # Enter steers the current turn. Tab puts the prompt in the next turn.
    window_id = control_context.terminal_window_id
    driver = TerminalDriver(control_context.terminal)
    if window_id is None or not driver.insert_text(window_id, message_text(request), paste=True):
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, "Codex did not receive the prompt",
        )
    if not driver.send_key(window_id, "tab"):
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, "Codex did not receive the Tab key",
        )
    return control_models.MessageDeliveryResult(request.request_id, control_models.MessageDeliveryStatus.QUEUED)


def _slash_command(request: control_models.SendText, configuration_directory: str) -> bool:
    # Codex sends a text whose first word is not a command name as a prompt,
    # for example a text that starts with a path such as `/Users/me/app.py`.
    first_word = next(iter(request.text.split()), "")
    names = {f"/{command.name}" for command in commands.slash_commands("", configuration_directory)}
    return not request.attachments and first_word in names


def _queue_refusal(control_context: control_models.ControlContext) -> str | None:
    window_id = control_context.terminal_window_id
    screen_driver = TerminalDriver(control_context.terminal)
    screen = None if window_id is None else screen_driver.read_text(window_id)
    if window_id is None or screen is None:
        return SCREEN_UNREADABLE_REASON
    if not composer_state.visible(screen):
        return DIALOG_OPEN_REASON
    return clear_composer(screen_driver, window_id)


def clear_composer(terminal_driver: TerminalDriver, window_id: WindowId) -> str | None:
    """Clear the native composer.

    Returns:
        The failure reason, or None on success.

    """
    try:
        composer.clear(terminal_driver, window_id)
    except composer.ComposerError as error:
        return str(error)
    return None


def submit_message(
    request: control_models.SendText,
    control_context: control_models.ControlContext,
    window_id: WindowId,
    send_state: SendState,
) -> control_models.ControlResult:
    """Submit a message with the required rewind handling.

    Returns:
        The terminal delivery result.

    """
    if not send_state.rewind_pending:
        return submit_text(request, control_context, send_state.submitted_message)
    try:
        composer.CodexComposer().insert(
            send_state.driver,
            window_id,
            send_state.submitted_message,
        )
    except composer.ComposerError as error:
        return control_models.ControlResult(
            request.request_id, control_models.ControlAcknowledgement.REJECTED, error_detail(error),
        )
    return control_result(
        request,
        succeeded=send_state.driver.send_key(window_id, "enter"),
        reason="the Codex message enter key was not delivered",
    )
