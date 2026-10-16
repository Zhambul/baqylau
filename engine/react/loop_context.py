# Copyright (c) 2026 Zhambyl Yermagambet
"""Define reaction-loop component requirements."""

from typing import Protocol

from audit.failures import CoalescingFailureRecorder, FailureContext
from domain import event_base
from engine.react.dependencies import ReactionLoopDependencies


class ReactionLoopContext(Protocol):
    """Provide shared reaction-loop state and operations."""

    dependencies: ReactionLoopDependencies
    failures: CoalescingFailureRecorder


def event_context(canonical_event: event_base.CanonicalEvent[event_base.EventPayload]) -> FailureContext:
    """Name the event of a failure.

    Returns:
        The session, the event, and the cursor of the event.

    """
    return FailureContext(
        session_id=canonical_event.session_id,
        event_id=canonical_event.event_id,
        cursor=canonical_event.cursor,
    )
