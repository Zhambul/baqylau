# Copyright (c) 2026 Zhambyl Yermagambet
"""Each alert of one scan reaches a channel, also when the page shows only the newest notice.

The notifier stopped the external alert of each notice while a browser was in
front of the user, because the page shows the notice. But the page keeps only
the newest notice. When two alerts were due in one scan, the second notice
replaced the first, and the first alert reached no channel.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import Mock

from dashboard import config
from domain import actor_state, ids, lifecycle, session_state
from notify import notifier, notifier_processing, presence, routing
from notify.channels import alert, retraction, telegram, webpush
from terminal.adapter import TerminalAdapter
from terminal.models.values import SESSION_WINDOW_TAG
from tests.fake_terminal import FakeSessions, FakeTerminal, window

if TYPE_CHECKING:
    import pytest

FIRST = ids.SessionId("session-one")
SECOND = ids.SessionId("session-two")
DEVICE = "desk-browser"
START = 1000.0
SETTLE_SECONDS = 20


class _Sessions:
    """Show two attended sessions whose lead status the test sets."""

    def __init__(self) -> None:
        self.status = dict.fromkeys((FIRST, SECOND), actor_state.ActorStatus.WORKING)

    def lead_sessions(self, session_ids: frozenset[ids.SessionId]) -> tuple[SimpleNamespace, ...]:
        return tuple(
            SimpleNamespace(session=_facts(session_id), lead=SimpleNamespace(status=status))
            for session_id, status in self.status.items()
            if session_id in session_ids
        )


class _Sent:
    """Keep the session of each page notice and of each alert outside the page."""

    def __init__(self) -> None:
        self.notices: list[ids.SessionId] = []
        self.external: list[ids.SessionId] = []

    def publish_notification(self, session_id: ids.SessionId, *_arguments: object) -> None:
        self.notices.append(session_id)

    def telegram_alert(self, payload: alert.Alert, _reason: str) -> SimpleNamespace:
        self.external.append(payload.session_id)
        return SimpleNamespace(ch="telegram", kind=payload.kind)

    def webpush_alert(
        self, payload: alert.Alert, subscriptions: list[object], *_arguments: object, **_options: object,
    ) -> SimpleNamespace | None:
        if not subscriptions:
            return None
        self.external.append(payload.session_id)
        return SimpleNamespace(ch="webpush", kind=payload.kind)


def _facts(session_id: ids.SessionId) -> session_state.SessionFacts:
    return session_state.SessionFacts(
        session_id=session_id,
        harness=ids.HarnessName("claude_code"),
        state=lifecycle.LifecycleState.RUNNING,
        working_directory=f"/work/{session_id}",
        started_at=1,
        lead_actor_id=ids.ActorId("lead"),
        title=f"title of {session_id}",
    )


def _patch(monkeypatch: pytest.MonkeyPatch, clock: SimpleNamespace, sent: _Sent) -> None:
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    for module in (notifier_processing, presence, routing):
        monkeypatch.setattr(module, "time", fake_time)
    for name, setting in (
        ("NOTIFY_TELEGRAM", True),
        ("NOTIFY_WEBPUSH", True),
        ("NOTIFY_TELEGRAM_ALWAYS", False),
        ("NOTIFICATION_DELAY_SECONDS", 0),
        ("NOTIFICATION_SETTLE_SECONDS", SETTLE_SECONDS),
    ):
        monkeypatch.setattr(config, name, setting)
    monkeypatch.setattr(telegram, "send_alert", sent.telegram_alert)
    monkeypatch.setattr(webpush, "send_alert", sent.webpush_alert)
    monkeypatch.setattr(retraction, "retract", lambda *_arguments, **_options: alert.OK)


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


def _notifier(sessions: _Sessions, signals: presence.Presence, sent: _Sent) -> notifier.Notifier:
    terminal = FakeTerminal(
        windows=[
            window("1", tags={SESSION_WINDOW_TAG: FIRST}, tab_is_focused=False),
            window("2", tags={SESSION_WINDOW_TAG: SECOND}, tab_id="tab-two", tab_is_focused=False),
        ],
    )
    return notifier.Notifier(
        notifier.NotifierDependencies(
            session_data_repository=Mock(lead_sessions=sessions.lead_sessions),
            terminal_adapter=TerminalAdapter(terminal.plugin(), FakeSessions({FIRST: "1", SECOND: "2"})),
            repository_queries=Mock(project_directory=str),
            dashboard_notification_state=Mock(publish_notification=sent.publish_notification),
            notification_setting_repository=Mock(alerting_enabled=lambda: True, muted_session_ids=frozenset),
            push_subscription_repository=Mock(subscriptions=_subscriptions),
            push_signing_key_repository=Mock(),
            presence=signals,
            audit_recorder=Mock(),
        ),
    )


def test_each_alert_of_one_scan_reaches_a_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """The page shows the newest notice, and each older alert of the scan goes out as a push."""
    clock = SimpleNamespace(now=START)
    sent = _Sent()
    _patch(monkeypatch, clock, sent)
    sessions = _Sessions()
    signals = presence.Presence()
    worker = _notifier(sessions, signals, sent)
    worker.scan()
    # Both turns end, and the interpreter writes both in one batch.
    sessions.status = dict.fromkeys((FIRST, SECOND), actor_state.ActorStatus.AWAITING_RESPONSE)
    worker.scan()
    # The user is at the dashboard, on another view, when the alerts are due.
    clock.now += SETTLE_SECONDS + 1
    signals.mark_device(DEVICE)

    worker.scan()

    assert sorted(sent.notices) == [FIRST, SECOND]
    assert sent.external == sent.notices[:-1]
