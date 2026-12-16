# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide cross-harness usage state."""

from functools import partial
from typing import Annotated

from fastapi import Depends

from app import (
    provider_harness_registry as registry_providers,
    provider_harness_sessions as session_providers,
    provider_notifications as notification_providers,
    provider_preference_storage as preferences,
)
from app.injection import singleton
from domain.ids import HarnessName
from harness.services import usage, usage_state as usage_states
from repository.contract.sessions import SessionRepository


@singleton
def usage_state(
    harnesses: registry_providers.Registry,
    updates: notification_providers.ApplicationUpdates,
    sessions: session_providers.Sessions,
    settings: preferences.NewSessions,
) -> usage_states.ApplicationUsageState:
    """Return shared cross-harness usage state.

    Returns:
        Shared cross-harness usage state.

    """
    return usage_states.ApplicationUsageState.configured(
        usage.HarnessUsageService(
            harnesses, partial(running_harnesses, sessions), hidden_harnesses=settings.hidden_harnesses,
        ),
        updates.publish,
    )


def running_harnesses(session_repository: SessionRepository) -> frozenset[HarnessName]:
    """Return the harnesses that have a running session.

    Returns:
        The harness names.

    """
    return frozenset(
        session.plugin.harness_info.name for session in session_repository.watchable() if session.plugin is not None
    )


UsageState = Annotated[usage_states.ApplicationUsageState, Depends(usage_state)]
