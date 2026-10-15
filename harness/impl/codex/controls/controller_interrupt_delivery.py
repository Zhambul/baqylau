# Copyright (c) 2026 Zhambyl Yermagambet
"""Own Codex control interrupt delivery."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from harness.impl.codex.controls.controller_rollout import rollout_abort_state
from harness.impl.codex.controls.controller_timeouts import INTERRUPT_CONFIRMATION_TIMEOUT_SECONDS
from harness.services.terminal_driver import TerminalDriver
from terminal.models.input import (
    KeySendRequest,
)
from terminal.models.values import WindowId as NativeWindowId

if TYPE_CHECKING:
    from domain.ids import WindowId
    from harness.impl.codex.controls.controller_results import RolloutPosition
    from harness.models import controls as control_models

WORKING_MARK = "esc to interrupt"


@dataclass(frozen=True)
class _InterruptDelivery:
    delivered: bool
    corroborated: bool


def _deliver_interrupt(
    control_context: control_models.ControlContext,
    window_id: WindowId,
    positions: tuple[RolloutPosition, ...],
) -> _InterruptDelivery:
    native_window_id = NativeWindowId(str(window_id))
    if not _interrupt_key_delivered(control_context, native_window_id):
        return _InterruptDelivery(delivered=False, corroborated=False)
    if _interrupt_corroborated(positions):
        return _InterruptDelivery(delivered=True, corroborated=True)
    if not _still_working(control_context, window_id):
        return _InterruptDelivery(delivered=True, corroborated=False)
    _interrupt_key_delivered(control_context, native_window_id)
    return _InterruptDelivery(delivered=True, corroborated=_interrupt_corroborated(positions))


def _still_working(control_context: control_models.ControlContext, window_id: WindowId) -> bool:
    # The turn can end just before the interrupt. On an idle prompt a second
    # Esc opens the transcript backtrack view.
    screen_driver = TerminalDriver(control_context.terminal)
    screen = screen_driver.read_text(window_id)
    return screen is not None and WORKING_MARK in screen


def _interrupt_key_delivered(control_context: control_models.ControlContext, window_id: NativeWindowId) -> bool:
    return control_context.terminal.input.send_key(KeySendRequest(window_id, "escape")).succeeded


def _interrupt_corroborated(positions: tuple[RolloutPosition, ...]) -> bool:
    deadline = time.monotonic() + INTERRUPT_CONFIRMATION_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        time.sleep(0.1)
        if any(rollout_abort_state(position.path, position.position)[0] for position in positions):
            return True
    return False
