# Copyright (c) 2026 Zhambyl Yermagambet
"""Check what happens to a scheduled alert before the notifier sends it."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from dashboard import config
from domain import ids, lifecycle, session_state
from domain.actor_state import ActorStatus
from notify import notifier, presence
from notify.channels import alert, retraction, telegram

if TYPE_CHECKING:
    from collections.abc import Collection

SESSION = ids.SessionId("session-one")
SETTLE_SECONDS = 60


class _ReadModel:
    """Show one attended session whose lead has a status that the test sets."""

    def __init__(self) -> None:
        self.status: ActorStatus | None = ActorStatus.WORKING

    def lead_sessions(self, session_ids: Collection[ids.SessionId]) -> tuple[SimpleNamespace, ...]:
        if SESSION not in session_ids:
            return ()
        facts = session_state.SessionFacts(
            session_id=SESSION,
            harness=ids.HarnessName("codex"),
            state=lifecycle.LifecycleState.RUNNING,
            working_directory="/work/project",
            started_at=1,
            lead_actor_id=ids.ActorId("lead"),
            title="Session title",
        )
        return (SimpleNamespace(session=facts, lead=SimpleNamespace(status=self.status)),)


class _Settings:
    """Store the alert switch and the muted sessions."""

    def __init__(self) -> None:
        self.hidden: tuple[ids.HarnessName, ...] = ()
        self.enabled = True
        self.muted: frozenset[ids.SessionId] = frozenset()

    def alerting_enabled(self) -> bool:
        return self.enabled

    def muted_session_ids(self) -> frozenset[ids.SessionId]:
        return self.muted


class _SentAlerts:
    """Keep the kind of each Telegram alert that the notifier sends."""

    def __init__(self) -> None:
        self.kinds: list[str] = []

    def send_alert(self, payload: alert.Alert, _reason: str) -> SimpleNamespace:
        self.kinds.append(payload.kind)
        return SimpleNamespace(ch="telegram", kind=payload.kind)


@pytest.fixture
def telegram_alerts(monkeypatch: pytest.MonkeyPatch) -> _SentAlerts:
    """Send Telegram alerts to a list, and keep each retraction in flight.

    Returns:
        The kinds of the sent alerts.

    """
    sent = _SentAlerts()
    monkeypatch.setattr(config, "NOTIFY_TELEGRAM", True)
    monkeypatch.setattr(config, "NOTIFICATION_DELAY_SECONDS", 0)
    monkeypatch.setattr(config, "NOTIFICATION_SETTLE_SECONDS", 0)
    monkeypatch.setattr(telegram, "send_alert", sent.send_alert)
    monkeypatch.setattr(retraction, "retract", lambda *_arguments, **_options: alert.PENDING)
    return sent


def _notifier(read_model: _ReadModel, settings: _Settings) -> notifier.Notifier:
    return notifier.Notifier(
        notifier.NotifierDependencies(
            session_data_repository=Mock(lead_sessions=read_model.lead_sessions),
            terminal_adapter=Mock(
                live_sessions=lambda: frozenset((SESSION,)), session_tab_focused=lambda _session_id: False,
            ),
            repository_queries=Mock(project_directory=str),
            dashboard_notification_state=Mock(),
            notification_setting_repository=Mock(
                alerting_enabled=settings.alerting_enabled,
                muted_session_ids=settings.muted_session_ids,
            ),
            push_subscription_repository=Mock(subscriptions=tuple),
            push_signing_key_repository=Mock(),
            presence=presence.Presence(),
            hidden_harnesses=lambda: settings.hidden,
            audit_recorder=Mock(),
        ),
    )


def test_new_alert_sent_during_retraction(telegram_alerts: _SentAlerts) -> None:
    """Send the next alert of a session while the delete of its old alert waits.

    A Telegram delete can be slow, or fail and wait for a retry. The pass that
    retracts the old alert must not cancel the new alert of the same session.
    """
    read_model = _ReadModel()
    session_notifier = _notifier(read_model, _Settings())
    session_notifier.scan()
    for status in (ActorStatus.AWAITING_ATTENTION, ActorStatus.WORKING, ActorStatus.AWAITING_RESPONSE):
        read_model.status = status
        session_notifier.scan()
    session_notifier.scan()

    assert telegram_alerts.kinds == ["asking", "done"]


@pytest.mark.parametrize("change", ["mute the session", "turn alerts off", "disable the harness"])
def test_scheduled_alert_dropped_on_mute(
    telegram_alerts: _SentAlerts,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    """Drop a scheduled alert when the user stops alerts before it is due."""
    read_model = _ReadModel()
    settings = _Settings()
    session_notifier = _notifier(read_model, settings)
    session_notifier.scan()
    monkeypatch.setattr(config, "NOTIFICATION_SETTLE_SECONDS", SETTLE_SECONDS)
    read_model.status = ActorStatus.AWAITING_RESPONSE
    session_notifier.scan()
    if change == "mute the session":
        settings.muted = frozenset((SESSION,))
    elif change == "disable the harness":
        settings.hidden = (ids.HarnessName("codex"),)
    else:
        settings.enabled = False
    for pending in tuple(session_notifier.pending.values()):
        session_notifier.pending[pending.session_id] = replace(pending, due_at=0)
    session_notifier.scan()

    assert not telegram_alerts.kinds
    assert not session_notifier.pending
