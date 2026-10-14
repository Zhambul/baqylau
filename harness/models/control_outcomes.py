# Copyright (c) 2026 Zhambyl Yermagambet
"""Define control outcome values."""

from __future__ import annotations

from dataclasses import dataclass

from domain.ids import RequestId
from domain.outcomes import PlanState
from harness.models.control_enums import ConfirmationOutcome, ControlAcknowledgement, MessageDeliveryStatus


@dataclass(frozen=True)
class ControlResult:
    """Represent a generic control result."""

    request_id: RequestId
    status: ControlAcknowledgement
    reason: str | None = None


@dataclass(frozen=True)
class DurableTitleResult(ControlResult):
    """Represent a title written to native harness storage."""


@dataclass(frozen=True)
class InterruptResult(ControlResult):
    """Represent an interrupt result."""

    restored_text: str = ""
    corroborated: bool = False


@dataclass(frozen=True, kw_only=True)
class PlanDecisionResult(ControlResult):
    """Represent a plan decision that the harness applied.

    The harness names the state, because one gesture can mean different
    states. In one harness "keep planning" rejects the plan. In another, the
    model goes on with the same plan and asks for changes. The harness also
    names the feedback text that it sent, because it can change the text
    that the person typed (for example, to one line).
    """

    state: PlanState
    feedback: str | None = None


@dataclass(frozen=True)
class MessageDeliveryResult:
    """Represent harness delivery of one message."""

    request_id: RequestId
    status: MessageDeliveryStatus


@dataclass(frozen=True)
class CommandResult(ControlResult):
    """Represent a command result."""

    confirmation: ConfirmationOutcome | None = None


@dataclass(frozen=True)
class RewindResult(ControlResult):
    """Represent a rewind result."""

    restored_text: str = ""
    degraded: bool = False
