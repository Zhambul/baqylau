# Copyright (c) 2026 Zhambyl Yermagambet
"""Confirm Grok commands against native session state."""

from pathlib import Path

from domain.ids import WindowId
from harness.impl.grok import composer, state
from harness.models import controls
from harness.services.terminal_driver import TerminalDriver

CANCEL_WAIT = 0.4
TARGET_PREFIX = 32
ACK = controls.ControlAcknowledgement.ACKNOWLEDGED
REJECT = controls.ControlAcknowledgement.REJECTED
UNKNOWN = controls.ControlAcknowledgement.INDETERMINATE


def command(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
) -> controls.ControlResult:
    """Run a slash command only in an idle composer.

    Returns:
        The confirmed result or the reason for rejection.

    """
    window = control_context.terminal_window_id
    driver = TerminalDriver(control_context.terminal)
    screen = driver.read_text(window) if window else None
    if window is None or control_context.lead_active or not composer.empty(screen):
        return controls.ControlResult(request.request_id, REJECT, "Grok needs an idle, empty input field")
    if isinstance(request, controls.Compact):
        sent = driver.submit_text(window, "/compact", paste=False)
        return controls.CommandResult(request.request_id, ACK if sent else REJECT)
    if isinstance(request, controls.ApplyRewind):
        return _rewind(request, driver, window)
    return _setting(request, control_context, driver, window)


def _setting(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
    terminal_driver: TerminalDriver,
    window_id: WindowId,
) -> controls.ControlResult:
    operation, argument, filename = _selection(request)
    if not argument or not argument.isprintable() or argument.startswith("-"):
        return controls.ControlResult(request.request_id, REJECT, "Invalid Grok setting")
    path = Path(control_context.session.source_reference) / filename
    if not terminal_driver.submit_text(window_id, f"/{operation} {argument}", paste=False):
        return controls.ControlResult(request.request_id, REJECT, "Grok command delivery failed")
    if not composer.wait(lambda: state.selection(path) == argument):
        return controls.ControlResult(request.request_id, UNKNOWN, "Grok did not confirm the change")
    if isinstance(request, controls.RenameSession):
        return controls.DurableTitleResult(request.request_id, ACK)
    return controls.CommandResult(request.request_id, ACK)


def _selection(request: controls.ControlRequest) -> tuple[str, str, str]:
    if isinstance(request, controls.SelectModel):
        return "model", request.model, state.MODEL
    if isinstance(request, controls.SelectEffort):
        return "effort", request.effort, state.EFFORT
    if isinstance(request, controls.RenameSession):
        return "rename", request.name.strip(), state.META
    return "", "", ""


def _rewind(
    request: controls.ApplyRewind,
    terminal_driver: TerminalDriver,
    window_id: WindowId,
) -> controls.RewindResult:
    if request.mode != "conversation" or request.newer_prompt_count < 0:
        return controls.RewindResult(request.request_id, REJECT, "Invalid Grok rewind target")
    if not _menu(terminal_driver, window_id):
        return controls.RewindResult(request.request_id, UNKNOWN, "Grok did not show the rewind menu")
    keys = ("down",) * request.newer_prompt_count
    if not terminal_driver.send_key(window_id, *keys, "enter"):
        return controls.RewindResult(request.request_id, UNKNOWN)
    target = " ".join(request.target_text.split())[:TARGET_PREFIX]
    if not target or not composer.wait(lambda: _confirmation(terminal_driver, window_id, target)):
        terminal_driver.send_key(window_id, "escape")
        return controls.RewindResult(request.request_id, REJECT, "Grok did not show the requested turn")
    return _restore(request, terminal_driver, window_id)


def _menu(terminal_driver: TerminalDriver, window_id: WindowId) -> bool:
    if not terminal_driver.submit_text(window_id, "/rewind", paste=False):
        return False
    if composer.wait(
        lambda: "cancel it before rewinding?" in (terminal_driver.read_text(window_id) or ""), CANCEL_WAIT,
    ):
        # The Stop hook can arrive before the terminal returns to idle.
        terminal_driver.insert_text(window_id, "n", paste=False)
        if composer.wait(lambda: composer.empty(terminal_driver.read_text(window_id))):
            terminal_driver.submit_text(window_id, "/rewind", paste=False)
    return composer.wait(lambda: "Rewind to which turn?" in (terminal_driver.read_text(window_id) or ""))


def _restore(
    request: controls.ApplyRewind,
    terminal_driver: TerminalDriver,
    window_id: WindowId,
) -> controls.RewindResult:
    if not terminal_driver.insert_text(window_id, "y", paste=False):
        return controls.RewindResult(request.request_id, UNKNOWN)
    visible = composer.wait(lambda: composer.visible(terminal_driver.read_text(window_id)))
    if not visible:
        return controls.RewindResult(request.request_id, UNKNOWN)
    return controls.RewindResult(request.request_id, ACK, restored_text=request.target_text)


def _confirmation(terminal_driver: TerminalDriver, window_id: WindowId, target: str) -> bool:
    screen = terminal_driver.read_text(window_id) or ""
    return f"Rewind conversation to “{target}" in " ".join(screen.split())
