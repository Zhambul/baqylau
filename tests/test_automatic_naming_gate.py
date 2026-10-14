# Copyright (c) 2026 Zhambyl Yermagambet
"""An automatic name holds the session gate only for its rename."""

from __future__ import annotations

import threading
import typing
from dataclasses import replace

from domain import ids as domain_ids
from harness import contract as harness_contract
from harness.impl.codex.plugin import plugin as codex_plugin
from harness.models import controls as control_models
from harness.services import terminal_gate
from tests import (
    automatic_naming_models_two,
    automatic_naming_service_support,
    automatic_naming_session_helper,
    automatic_naming_values,
)

if typing.TYPE_CHECKING:
    from collections import abc as collections_abc

    from harness.models.session import Session

MODEL_SECONDS = 2.0


class _BlockedNamer(automatic_naming_models_two.RecordingNamer):
    """Hold the small-model call until the test releases it."""

    def __init__(self) -> None:
        """Create the events of the model call."""
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()
        self.released = False

    def requested_name(
        self,
        stored_session: Session,
        request_id: domain_ids.RequestId,
        apply_title: collections_abc.Callable[[str], control_models.ControlResult],
    ) -> control_models.ControlResult:
        """Wait as the small model does, then apply the title.

        Returns:
            The result from the title callback.

        """
        self.started.set()
        self.released = self.release.wait(MODEL_SECONDS)
        return super().requested_name(stored_session, request_id, apply_title)


class _GateRecordingHandler(automatic_naming_models_two.AcknowledgingHandler):
    """Record whether a gesture held the session gate when its harness step ran."""

    def __init__(self) -> None:
        """Create the gate that the control service shares."""
        super().__init__()
        self.gate = terminal_gate.SessionTerminalGate()
        self.gate_held: list[bool] = []

    def __call__(
        self,
        control_request: control_models.ControlRequest,
        control_context: control_models.ControlContext,
    ) -> control_models.ControlResult:
        """Record the gate, then acknowledge the request.

        Returns:
            The acknowledged result.

        """
        with self.gate.enter_if_free(control_request.session_id) as entered:
            self.gate_held.append(not entered)
        return super().__call__(control_request, control_context)


def test_stop_does_not_wait_for_the_naming_model() -> None:
    """Let a Stop of the session pass while the small model makes the title.

    The model call can take 30 s for each provider attempt, and it does not
    use the terminal. The rename that follows is a terminal operation, so it
    still holds the gate.
    """
    gate_handler = _GateRecordingHandler()
    namer = _BlockedNamer()
    service = automatic_naming_service_support.control_service(
        _session(gate_handler),
        namer,
        automatic_naming_models_two.Effects(),
        automatic_naming_models_two.RecordingTitleAdapter(),
        gate_handler.gate,
    )
    naming = threading.Thread(
        target=service.auto_name_session,
        args=(control_models.AutoNameSession(automatic_naming_values.SESSION_ID, domain_ids.RequestId("name-1")),),
    )
    naming.start()
    namer.started.wait(MODEL_SECONDS)

    stopped = service.interrupt(
        control_models.Interrupt(automatic_naming_values.SESSION_ID, domain_ids.RequestId("stop-1")),
    )
    namer.release.set()
    naming.join()

    assert stopped.status == control_models.ControlAcknowledgement.ACKNOWLEDGED
    # The model call ended only when the test released it, after the Stop.
    assert namer.released
    assert [type(request) for request in gate_handler.requests] == [
        control_models.Interrupt,
        control_models.RenameSession,
    ]
    assert gate_handler.gate_held == [True, True]


def _session(gate_handler: _GateRecordingHandler) -> Session:
    control_handler = typing.cast("harness_contract.ControlHandler", gate_handler)
    return replace(
        automatic_naming_session_helper.session(),
        plugin=replace(
            codex_plugin,
            controller=harness_contract.HarnessController({
                control_models.ControlName.RENAME_SESSION: control_handler,
                control_models.ControlName.INTERRUPT: control_handler,
            }),
        ),
    )
