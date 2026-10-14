# Copyright (c) 2026 Zhambyl Yermagambet
"""The notifier reads a burst of store commits in one scan, and a deadline does not wait.

Each store commit woke the notifier, and each wake read the sessions and the
terminal. On a busy daemon the notifier used about a quarter of one core. A
change now waits until one scan interval after the start of the last scan, but
a delivery deadline that comes first does not wait.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from threading import Event
from typing import TYPE_CHECKING
from unittest.mock import Mock

from core.change_signal import ChangeSignal
from domain.actor_state import ActorStatus
from domain.ids import SessionId
from notify import notifier as notifier_module
from tests.worker_test_support import running_worker

if TYPE_CHECKING:
    import pytest

EXPECTED_READS = 2
BURST_COMMITS = 10
BURST_GAP_SECONDS = 0.005
DEADLINE_SECONDS = 0.03
LONG_SCAN_INTERVAL_SECONDS = 30.0
SCAN_METHOD = "scan"


@dataclass
class _ChangeBeforeDeadlineScan:
    notifier: notifier_module.Notifier
    changes: ChangeSignal
    scanned: Event = field(default_factory=Event)
    calls: int = 0

    def __call__(self) -> None:
        """Set a deadline and publish a change during the first scan, and record the next scan."""
        self.calls += 1
        if self.calls > 1:
            self.notifier.pending.clear()
            self.scanned.set()
            return
        session_id = SessionId("deadline")
        due_at = time.monotonic() + DEADLINE_SECONDS
        self.notifier.pending[session_id] = notifier_module.PendingNotification(
            session_id, ActorStatus.AWAITING_RESPONSE, "done", "test", "finished", due_at,
        )
        self.changes.publish()


def test_burst_of_changes_gets_one_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the commits of a short burst in one scan, and not in one scan for each commit."""
    changes = ChangeSignal()
    notifier = notifier_module.Notifier(Mock(changes=changes))
    scanned = Event()
    scan = Mock(side_effect=scanned.set)
    monkeypatch.setattr(notifier, SCAN_METHOD, scan)
    with running_worker(notifier.run, notifier.stop) as worker:
        assert scanned.wait(1)
        scanned.clear()
        for _ in range(BURST_COMMITS):
            changes.publish()
            time.sleep(BURST_GAP_SECONDS)
        assert scanned.wait(1)
        time.sleep(notifier_module.SCAN_INTERVAL_SECONDS)
        assert scan.call_count == EXPECTED_READS
    assert not worker.is_alive()


def test_change_does_not_hold_back_a_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deliver at the deadline when a change came first and the scan interval ends later."""
    monkeypatch.setattr(notifier_module, "SCAN_INTERVAL_SECONDS", LONG_SCAN_INTERVAL_SECONDS)
    changes = ChangeSignal()
    notifier = notifier_module.Notifier(Mock(changes=changes))
    scan = _ChangeBeforeDeadlineScan(notifier, changes)
    monkeypatch.setattr(notifier, SCAN_METHOD, scan)
    with running_worker(notifier.run, notifier.stop) as worker:
        assert scan.scanned.wait(1)
        assert scan.calls == EXPECTED_READS
    assert not worker.is_alive()
