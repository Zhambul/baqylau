# Copyright (c) 2026 Zhambyl Yermagambet
"""A Telegram alert that got no answer tries again, unless the notifier took it back.

An escalation comes five minutes after the push, often after the computer went
to sleep. A send right after the wake can come before the network is up. The
live audit showed 5 failed sends in 153, each with no answer (a name lookup
error, a handshake time-out, a reset connection), and none was sent again.
"""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import Mock

import httpx

from domain.actor_state import ActorStatus
from domain.ids import SessionId
from notify.channels import alert, telegram_alert, telegram_credentials

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

MESSAGE_ID = 7
CHAT_ID = 42
WAIT_SECONDS = 5.0
POLL_SECONDS = 0.01
REQUESTS_WITH_ONE_RETRY = 2
ALERT = alert.Alert(
    session_id=SessionId("session-one"), state=ActorStatus.AWAITING_RESPONSE, kind="done", project="p", title="t",
)


class _Network:
    """Answer no request until the network is up."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.requests = 0

    def post(self, *_arguments: object, **_options: object) -> httpx.Response:
        self.requests += 1
        if self.requests <= self.failures:
            message = "[Errno 8] nodename nor servname provided, or not known"
            raise httpx.ConnectError(message)
        sent = {"message_id": MESSAGE_ID, "chat": {"id": CHAT_ID}}
        return httpx.Response(httpx.codes.OK, json={"ok": True, "result": sent})


def _network(monkeypatch: pytest.MonkeyPatch, failures: int) -> _Network:
    network = _Network(failures)
    monkeypatch.setattr(httpx, "post", network.post)
    monkeypatch.setattr(telegram_credentials, "token", lambda: "token")
    monkeypatch.setattr(telegram_credentials, "chat_id", lambda: str(CHAT_ID))
    monkeypatch.setattr(telegram_alert, "audit_record", Mock())
    return network


def _finished(telegram_handle: telegram_alert.TelegramHandle | None) -> telegram_alert.TelegramHandle:
    assert telegram_handle is not None
    deadline = time.monotonic() + WAIT_SECONDS
    while not telegram_handle.done and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
    return telegram_handle


def _module_time(sleep: Callable[[float], object]) -> SimpleNamespace:
    return SimpleNamespace(monotonic=time.monotonic, sleep=sleep)


def test_unanswered_send_tries_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """A send with no answer tries again, and the message can then be taken back."""
    network = _network(monkeypatch, failures=1)
    monkeypatch.setattr(telegram_alert, "time", _module_time(lambda _seconds: None))

    sent = _finished(telegram_alert.send_alert(ALERT, "escalation"))

    assert sent.msg_id == MESSAGE_ID
    assert network.requests == REQUESTS_WITH_ONE_RETRY


class _TakeBack:
    """Take the alert back while the send waits to try again."""

    def __init__(self) -> None:
        self.handles: list[telegram_alert.TelegramHandle] = []
        self.known = threading.Event()

    def sleep(self, _seconds: float) -> None:
        self.known.wait(WAIT_SECONDS)
        telegram_alert.retract_alert(self.handles[0])


def test_taken_back_send_does_not_try_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """The notifier takes the alert back in the wait, so the send does not try again."""
    network = _network(monkeypatch, failures=1)
    take_back = _TakeBack()
    monkeypatch.setattr(telegram_alert, "time", _module_time(take_back.sleep))

    sending = telegram_alert.send_alert(ALERT, "escalation")
    assert sending is not None
    take_back.handles.append(sending)
    take_back.known.set()

    assert _finished(sending).msg_id is None
    assert network.requests == 1
    assert telegram_alert.retract_alert(sending) == alert.NOTHING
