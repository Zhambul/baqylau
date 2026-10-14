# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the user's presence at one moment for the notice, the alert, and the escalation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.actor_state import ActorStatus
from tests.notifier_presence_support import DEVICE, ESCALATION_SECONDS, SESSION, SETTLE_SECONDS, START, Alerts

if TYPE_CHECKING:
    import pytest

TURN_END = START + 1
# Stop hook feedback starts the next turn about 0.1 s after the turn end.
NEXT_TURN = TURN_END + SETTLE_SECONDS / 100
PUSH = TURN_END + SETTLE_SECONDS
ESCALATION = PUSH + ESCALATION_SECONDS
EARLIER_BEAT = START - 100


def test_done_reaches_a_page_that_came_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """Show the notice on a page that is in front of the user when the alert is due.

    The notice went out at the turn end, to a page that was not in front of
    the user, so the page did not show it. When the user came back to the
    dashboard before the settle wait ended, the active page suppressed the
    external alert, and the alert reached no channel.
    """
    alerts = Alerts(monkeypatch)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.now = TURN_END + SETTLE_SECONDS / 2
    alerts.presence.mark_device(DEVICE)

    alerts.at(PUSH)

    assert alerts.sent.notices == [True]
    assert not alerts.sent.webpush
    assert not alerts.sent.telegram


def test_no_notice_for_a_short_turn_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """Show no "is done" notice when the next turn starts at once, as after Stop hook feedback."""
    alerts = Alerts(monkeypatch)
    alerts.presence.mark_device(DEVICE)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.at(NEXT_TURN, ActorStatus.WORKING)
    alerts.at(PUSH)

    assert alerts.sent.notices == []


def test_a_look_in_the_wait_drops_the_escalation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send no Telegram escalation after the user looked at the session and left."""
    alerts = Alerts(monkeypatch)
    alerts.now = EARLIER_BEAT
    alerts.presence.mark_device(DEVICE)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.at(PUSH)
    assert alerts.sent.webpush == ["done"]
    alerts.now = PUSH + ESCALATION_SECONDS / 4
    alerts.presence.mark_device(DEVICE)
    alerts.presence.mark_viewing(SESSION)
    alerts.now = PUSH + ESCALATION_SECONDS / 2
    alerts.presence.mark_away(DEVICE, SESSION)

    alerts.at(ESCALATION)

    assert alerts.sent.telegram == []


def test_escalation_without_a_look(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send the Telegram escalation when the user did not look at the session."""
    alerts = Alerts(monkeypatch)
    alerts.now = EARLIER_BEAT
    alerts.presence.mark_device(DEVICE)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.at(PUSH)

    alerts.at(ESCALATION)

    assert alerts.sent.telegram == [("done", "escalation")]


def test_no_alert_while_the_session_tab_is_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send no external alert while the session's own terminal tab has the focus."""
    alerts = Alerts(monkeypatch, tab_is_focused=True)
    alerts.now = EARLIER_BEAT
    alerts.presence.mark_device(DEVICE)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)

    alerts.at(PUSH)

    assert alerts.sent.webpush == []
    assert alerts.sent.telegram == []
