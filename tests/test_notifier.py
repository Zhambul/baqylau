# Copyright (c) 2026 Zhambyl Yermagambet
"""Notification scanning uses one terminal snapshot for all sessions."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from dashboard.services.notices import DashboardNotificationState
from domain import ids as domain_ids, lifecycle, session_state
from notify import notifier as notifier_module, presence as presence_module
from repository.contract.session_data import SessionDataRepository, SessionLead

if TYPE_CHECKING:
    from collections.abc import Collection

    from audit.recorder import AuditRecorder
    from core.repository import RepositoryQueries
    from repository.contract.preferences import (
        NotificationSettingRepository,
        PushSigningKeyRepository,
        PushSubscriptionRepository,
    )
    from terminal.adapter import TerminalAdapter


CODEX_HARNESS = domain_ids.HarnessName("codex")
ON_SCREEN = domain_ids.SessionId("session-one")


def _session_data(session_id_text: str) -> SessionLead:
    session_id = domain_ids.SessionId(session_id_text)
    return SessionLead(
        session=session_state.SessionFacts(
            session_id=session_id,
            harness=CODEX_HARNESS,
            state=lifecycle.LifecycleState.RUNNING,
            working_directory="/work",
            started_at=1.0,
            lead_actor_id=domain_ids.ActorId(f"{session_id_text}:lead"),
        ),
        lead=None,
    )


class CountingTerminal:
    """Show one session on screen, and count the window listings."""

    def __init__(self) -> None:
        """Initialize the object."""
        self.calls = 0

    def live_sessions(self) -> frozenset[domain_ids.SessionId]:
        """Record one window listing.

        Returns:
            The one session on screen.

        """
        self.calls += 1
        return frozenset((ON_SCREEN,))


class RecordingSessions:
    """Record which sessions a scan reads."""

    def __init__(self) -> None:
        """Initialize the object."""
        self.requested: frozenset[domain_ids.SessionId] = frozenset()

    def lead_sessions(self, session_ids: Collection[domain_ids.SessionId]) -> tuple[SessionLead, ...]:
        """Record one read.

        Returns:
            The named sessions.

        """
        self.requested = frozenset(session_ids)
        return tuple(_session_data(str(session_id)) for session_id in sorted(self.requested))


def test_scan_reads_only_sessions_on_screen() -> None:
    """A scan lists the windows one time, then reads only the sessions that have a window.

    A scan read each stored session with its lead actor after each store
    commit, and the stored sessions grow with the history of the user.
    """
    terminal = CountingTerminal()
    sessions = RecordingSessions()
    notifier = notifier_module.Notifier(
        notifier_module.NotifierDependencies(
            session_data_repository=cast("SessionDataRepository", sessions),
            terminal_adapter=cast("TerminalAdapter", terminal),
            repository_queries=cast("RepositoryQueries", SimpleNamespace(project_directory=lambda path: path)),
            dashboard_notification_state=DashboardNotificationState(),
            notification_setting_repository=cast(
                "NotificationSettingRepository",
                SimpleNamespace(muted_session_ids=frozenset),
            ),
            push_subscription_repository=cast("PushSubscriptionRepository", object()),
            push_signing_key_repository=cast("PushSigningKeyRepository", object()),
            presence=cast("presence_module.Presence", object()),
            audit_recorder=cast("AuditRecorder", object()),
        ),
    )

    notifier.scan()

    assert terminal.calls == 1
    assert sessions.requested == frozenset((ON_SCREEN,))
    assert notifier.previous_states == {ON_SCREEN: None}


def test_dashboard_notice_state_publishes_each() -> None:
    """Verify dashboard notification state publishes each new notice."""
    changes = []
    state = DashboardNotificationState(lambda: changes.append("changed"))

    state.publish_notification(domain_ids.SessionId("session-one"), "done", "baqylau", "finished")
    state.publish_notification(domain_ids.SessionId("session-two"), "asking", "api", "needs you")

    assert changes == ["changed", "changed"]
    notice = state.notification()
    assert notice is not None
    assert notice.revision == len(changes)
