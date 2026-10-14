# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the facts of the actor-end and session-end tests."""

from __future__ import annotations

from tests import (
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain

CHILD_START_TIME = 10.0
CHILD_FINISH_TIME = 50.0
LATE_RECORD_TIME = 45.0
SESSION_END_TIME = 9000.0


def child_start() -> session_domain.event_actor.ActorStarted:
    """Return the start of the child.

    Returns:
        The start of the child.

    """
    return session_domain.event_actor.ActorStarted(
        session_values.CHILD_ACTOR_NAME, session_domain.messaging.ActorRole.CHILD,
    )


def shell(
    shell_id: session_domain.ids.ShellId,
    execution: session_domain.outcomes.ExecutionMode = session_domain.outcomes.ExecutionMode.FOREGROUND,
) -> session_domain.event_shell.ShellStarted:
    """Return the start of a shell.

    Returns:
        The start of the shell.

    """
    return session_domain.event_shell.ShellStarted(shell_id, session_values.SHELL_COMMAND_CONTENT, execution, None)


def session_end() -> session_domain.event_base.CanonicalEvent[session_domain.event_base.EventPayload]:
    """Return the end of the session at its fixed time.

    Returns:
        The committed end of the session.

    """
    return folding.committed(
        session_domain.event_session.SessionFinished(session_domain.outcomes.Outcome.SUCCEEDED, "other"),
        occurred_at=SESSION_END_TIME,
    )


def child_fact(
    payload: session_domain.event_base.EventPayload, occurred_at: float,
) -> session_domain.event_base.CanonicalEvent[session_domain.event_base.EventPayload]:
    """Return a fact of the child at a time.

    Returns:
        The committed fact of the child.

    """
    return folding.committed(
        payload, actor_id=session_values.CHILD, parent_actor_id=session_values.LEAD, occurred_at=occurred_at,
    )
