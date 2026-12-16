# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the targets for silent removal of a notification."""

from unittest.mock import Mock

import pytest

from dashboard import config
from notify.channels import webpush_alerts
from notify.channels.alert import NOTHING, OK
from notify.channels.webpush_payloads import WebPushHandle
from notify.presence import RoutedSubscription


def test_retraction_skips_apple(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send only to the non-Apple target of a mixed group."""
    thread = Mock()
    monkeypatch.setattr(config, "RESOLVE_PUSH", True)
    monkeypatch.setattr(webpush_alerts.threading, "Thread", thread)
    apple = RoutedSubscription(
        endpoint="https://web.push.apple.com/example", device="tablet", label=None, keys={"p256dh": "", "auth": ""},
    )
    other = RoutedSubscription(
        endpoint="https://example.org/push", device="desktop", label=None, keys={"p256dh": "", "auth": ""},
    )
    assert webpush_alerts.retract_alert(WebPushHandle(subs=[apple])) == NOTHING
    thread.assert_not_called()
    handle = WebPushHandle(subs=[apple, other])
    assert webpush_alerts.retract_alert(handle) == OK
    assert thread.call_args.kwargs["args"][0] == [other]
    assert handle.subs == [apple, other]
