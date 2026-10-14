# Copyright (c) 2026 Zhambyl Yermagambet
"""Build a notifier with fake alert channels, a test clock, and one session window."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import Mock

from dashboard import config
from domain import actor_state, ids, lifecycle, session_state
from notify import notifier, notifier_processing, presence, routing
from notify.channels import alert, retraction, telegram, webpush
from terminal.adapter import TerminalAdapter
from terminal.models.values import SESSION_WINDOW_TAG, WindowInfo
from tests.fake_terminal import FakeSessions, FakeTerminal, window

if TYPE_CHECKING:
    import pytest

SESSION = ids.SessionId("session-one")
SESSION_WINDOW = "7"
DEVICE = "desk-browser"
START = 1000.0
SETTLE_SECONDS = 20
ESCALATION_SECONDS = 300


class _Session:
    """Show one attended session whose lead has a status that the test sets."""

    def __init__(self) -> None:
        self.status = actor_state.ActorStatus.WORKING

    def lead_sessions(self, session_ids: frozenset[ids.SessionId]) -> tuple[SimpleNamespace, ...]:
        if SESSION not in session_ids:
            return ()
        facts = session_state.SessionFacts(
            session_id=SESSION,
            harness=ids.HarnessName("claude_code"),
            state=lifecycle.LifecycleState.RUNNING,
            working_directory="/work/project",
            started_at=1,
            lead_actor_id=ids.ActorId("lead"),
            title="Session title",
        )
        return (SimpleNamespace(session=facts, lead=SimpleNamespace(status=self.status)),)


class _Sent:
    """Keep each external alert, and the presence at each in-page notice."""

    def __init__(self, signals: presence.Presence) -> None:
        self.presence = signals
        self.telegram: list[tuple[str, str]] = []
        self.webpush: list[str] = []
        # For each notice: True when a browser was in front of the user, so that the page showed it.
        self.notices: list[bool] = []

    def telegram_alert(self, payload: alert.Alert, reason: str) -> SimpleNamespace:
        self.telegram.append((payload.kind, reason))
        return SimpleNamespace(ch="telegram", kind=payload.kind)

    def webpush_alert(
        self,
        payload: alert.Alert,
        subscriptions: list[presence.RoutedSubscription],
        *_arguments: object,
        **_options: object,
    ) -> SimpleNamespace | None:
        if not subscriptions:
            return None
        self.webpush.append(payload.kind)
        return SimpleNamespace(ch="webpush", kind=payload.kind)

    def publish_notification(self, *_arguments: object) -> None:
        self.notices.append(self.presence.device_active())


class Alerts:
    """Hold a notifier whose clock, session status, and presence the test sets."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, tab_is_focused: bool = False) -> None:
        """Build the notifier and scan once, so that it knows the first status."""
        self.now = START
        self.presence = presence.Presence()
        self.sent = _Sent(self.presence)
        self.session = _Session()
        _patch(monkeypatch, self)
        self.terminal = FakeTerminal(windows=[_session_window(tab_is_focused=tab_is_focused)])
        self.notifier = notifier.Notifier(
            notifier.NotifierDependencies(
                session_data_repository=Mock(lead_sessions=self.session.lead_sessions),
                terminal_adapter=TerminalAdapter(self.terminal.plugin(), FakeSessions({SESSION: SESSION_WINDOW})),
                repository_queries=Mock(project_directory=str),
                dashboard_notification_state=Mock(publish_notification=self.sent.publish_notification),
                notification_setting_repository=Mock(alerting_enabled=lambda: True, muted_session_ids=frozenset),
                push_subscription_repository=Mock(subscriptions=_subscriptions),
                push_signing_key_repository=Mock(),
                presence=self.presence,
                audit_recorder=Mock(),
            ),
        )
        self.notifier.scan()

    def monotonic(self) -> float:
        """Give the time that the test set.

        Returns:
            The test time.

        """
        return self.now

    def focus_tab(self, *, focused: bool) -> None:
        """Put the session's terminal tab in front of the user, or take it away."""
        self.terminal.windows_on_screen = [_session_window(tab_is_focused=focused)]

    def at(self, now: float, status: actor_state.ActorStatus | None = None) -> None:
        """Move the clock, set the lead status, and scan."""
        self.now = now
        if status is not None:
            self.session.status = status
        self.notifier.scan()


def _session_window(*, tab_is_focused: bool) -> WindowInfo:
    return window(SESSION_WINDOW, tags={SESSION_WINDOW_TAG: SESSION}, tab_is_focused=tab_is_focused)


def _subscriptions() -> tuple[SimpleNamespace, ...]:
    return (
        SimpleNamespace(
            endpoint="https://push.invalid/1",
            device_id=DEVICE,
            device_label="desk",
            public_key="key",
            authentication_secret="",
        ),
    )


def _patch(monkeypatch: pytest.MonkeyPatch, alerts: Alerts) -> None:
    fake_time = SimpleNamespace(monotonic=alerts.monotonic)
    for module in (notifier_processing, presence, routing):
        monkeypatch.setattr(module, "time", fake_time)
    for name, setting in (
        ("NOTIFY_TELEGRAM", True),
        ("NOTIFY_WEBPUSH", True),
        ("NOTIFY_TELEGRAM_ALWAYS", False),
        ("NOTIFICATION_DELAY_SECONDS", 0),
        ("NOTIFICATION_SETTLE_SECONDS", SETTLE_SECONDS),
        ("ESCALATION_DELAY_SECONDS", ESCALATION_SECONDS),
    ):
        monkeypatch.setattr(config, name, setting)
    monkeypatch.setattr(telegram, "send_alert", alerts.sent.telegram_alert)
    monkeypatch.setattr(webpush, "send_alert", alerts.sent.webpush_alert)
    monkeypatch.setattr(retraction, "retract", lambda *_arguments, **_options: alert.OK)
