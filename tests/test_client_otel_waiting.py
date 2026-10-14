# Copyright (c) 2026 Zhambyl Yermagambet
"""Send an OTLP export again when the daemon did not accept it.

Claude Code can export its cost as deltas, so an export that a restarting
daemon did not get was lost for good.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.test_client_loading import load_shared

if TYPE_CHECKING:
    import pytest

LOST = b"lost-export"
NEXT = b"next-export"


class _Daemon:
    """Accept exports only while it is up."""

    def __init__(self) -> None:
        self.up = False
        self.accepted: list[bytes] = []

    def deliver(self, body: bytes, _host: str, _port: int) -> bool:
        if self.up:
            self.accepted.append(body)
        return self.up


def test_export_waits_for_the_daemon(monkeypatch: pytest.MonkeyPatch) -> None:
    """An export that the daemon did not accept goes again after the next accepted export."""
    receiver = load_shared("claude_otel")
    daemon = _Daemon()
    monkeypatch.setattr(receiver, "deliver", daemon.deliver)
    server = receiver.TelemetryServer(0, "127.0.0.1", 1)
    with server:
        assert not server.deliver(LOST)
        daemon.up = True
        assert server.deliver(NEXT)
        assert server.deliver(NEXT)

    assert daemon.accepted == [NEXT, LOST, NEXT]
    assert not server.waiting
