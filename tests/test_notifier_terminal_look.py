# Copyright (c) 2026 Zhambyl Yermagambet
"""A look at the terminal tab of a session in the escalation wait drops the Telegram escalation.

A look at the tab counted only when the tab was in front at the moment of the
escalation. So when the user read the session in its terminal tab after the
push, and then went to another tab, Telegram still sent the escalation. The
notifier scans at each store commit, and now records each scan that finds the
tab in front, as a viewing beat records a look of a page.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.actor_state import ActorStatus
from tests.notifier_presence_support import DEVICE, ESCALATION_SECONDS, SETTLE_SECONDS, START, Alerts

if TYPE_CHECKING:
    import pytest

TURN_END = START + 1
PUSH = TURN_END + SETTLE_SECONDS
ESCALATION = PUSH + ESCALATION_SECONDS
EARLIER_BEAT = START - 100


def _pushed(monkeypatch: pytest.MonkeyPatch) -> Alerts:
    """Push the alert of a turn end to a browser that the user used before.

    Returns:
        The alerts after the push.

    """
    alerts = Alerts(monkeypatch)
    alerts.now = EARLIER_BEAT
    alerts.presence.mark_device(DEVICE)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.at(PUSH)
    assert alerts.sent.webpush == ["done"]
    return alerts


def test_tab_look_in_the_wait_drops_escalation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send no escalation after the user read the session in its terminal tab and went away."""
    alerts = _pushed(monkeypatch)
    alerts.focus_tab(focused=True)
    alerts.at(PUSH + ESCALATION_SECONDS / 4)
    alerts.focus_tab(focused=False)
    alerts.at(PUSH + ESCALATION_SECONDS / 2)

    alerts.at(ESCALATION)

    assert alerts.sent.telegram == []


def test_tab_look_before_push_keeps_escalation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send the escalation when the only look at the terminal tab came before the push."""
    alerts = Alerts(monkeypatch)
    alerts.now = EARLIER_BEAT
    alerts.presence.mark_device(DEVICE)
    alerts.focus_tab(focused=True)
    alerts.at(START + 1 / 2)
    alerts.focus_tab(focused=False)
    alerts.at(TURN_END, ActorStatus.AWAITING_RESPONSE)
    alerts.at(PUSH)

    alerts.at(ESCALATION)

    assert alerts.sent.telegram == [("done", "escalation")]
