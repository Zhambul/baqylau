# Copyright (c) 2026 Zhambyl Yermagambet
"""Deliver controls to the Grok terminal assigned to the session."""

from types import MappingProxyType

from harness import contract
from harness.impl.grok import answers, commands, composer, launcher, planning
from harness.models import controls
from harness.services.terminal_driver import TerminalDriver
from terminal.models import tabs, values

ACK = controls.ControlAcknowledgement.ACKNOWLEDGED
REJECT = controls.ControlAcknowledgement.REJECTED


def send(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
) -> controls.ControlOutcome:
    """Submit text in an open composer.

    Returns:
        The queue or delivery state.

    """
    window = control_context.terminal_window_id
    if not isinstance(request, controls.SendText) or window is None:
        return controls.ControlResult(request.request_id, REJECT, "Grok needs a terminal")
    driver = TerminalDriver(control_context.terminal)
    current = composer.draft(driver.read_text(window))
    text = launcher.prompt(request.text, request.attachments)
    if current is None or (current and current != text and not request.replace_terminal_draft):
        return controls.ControlResult(request.request_id, REJECT, "Grok input is busy")
    if not composer.GrokComposer().deliver(driver, window, current, text):
        return controls.ControlResult(request.request_id, REJECT, "Grok did not accept the input")
    delivery = controls.MessageDeliveryStatus
    return controls.MessageDeliveryResult(
        request.request_id, delivery.QUEUED if control_context.lead_active else delivery.SENT,
    )


def close(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
) -> controls.ControlResult:
    """Close the terminal that belongs to the session.

    Returns:
        The terminal result.

    """
    window = control_context.terminal_window_id
    if window is None:
        return controls.ControlResult(request.request_id, REJECT, "Grok has no terminal")
    target = tabs.TabCloseRequest(values.WindowId(str(window)))
    result = control_context.terminal.tabs.close_tab(target)
    return controls.ControlResult(request.request_id, ACK if result.succeeded else REJECT, result.reason)


def active(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
) -> controls.ControlResult:
    """Use the native interrupt and background keys.

    Returns:
        The terminal key result. Grok reports the turn outcome in its hooks.

    """
    window = control_context.terminal_window_id
    if window is None or (isinstance(request, controls.Background) and not control_context.lead_active):
        return controls.ControlResult(request.request_id, REJECT, "Grok has no active turn")
    driver = TerminalDriver(control_context.terminal)
    # The pager can show the new turn before the first prompt hook arrives.
    busy = composer.wait(lambda: composer.cancellable(driver.read_text(window)), 1)
    if not busy and not control_context.lead_active:
        return controls.ControlResult(request.request_id, REJECT, "Grok has no active turn")
    if composer.draft(driver.read_text(window)):
        return controls.ControlResult(request.request_id, REJECT, "Grok has a draft")
    if isinstance(request, controls.Background):
        moved = composer.GrokComposer().background(driver, window)
        return controls.ControlResult(request.request_id, ACK if moved else REJECT)
    sent = driver.send_key(window, "ctrl+c")
    return controls.InterruptResult(request.request_id, ACK if sent else REJECT, corroborated=False)


Name = controls.ControlName
HANDLERS: MappingProxyType[controls.ControlName, contract.ControlHandler] = MappingProxyType({
    Name.SEND_TEXT: send,
    Name.CLOSE_SESSION: close,
    Name.INTERRUPT: active,
    Name.BACKGROUND: active,
    Name.RENAME_SESSION: commands.command,
    Name.SELECT_MODEL: commands.command,
    Name.SELECT_EFFORT: commands.command,
    Name.COMPACT: commands.command,
    Name.APPLY_REWIND: commands.command,
    Name.DECIDE_PLAN: planning.plan,
    Name.READ_PLAN_CHOICES: planning.plan,
    Name.ANSWER_QUESTION: answers.answer,
})
controller = contract.HarnessController(HANDLERS)
