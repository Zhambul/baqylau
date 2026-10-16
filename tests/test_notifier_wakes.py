# Copyright (c) 2026 Zhambyl Yermagambet
"""The notifier scans after a change of a session, and not after a commit of other data.

Each store commit woke the notifier, and each scan asked the terminal for its
windows. Most commits change no session: raw input, interpretations, marks.
"""

from threading import Event
from unittest.mock import Mock

import pytest

from core.change_signal import APPLICATION_CHANGE, STORE_CHANGE, Change, ChangeSignal
from domain.ids import SessionId
from notify.notifier import Notifier
from tests.worker_test_support import running_worker

EXPECTED_SCANS = 2
# Longer than the scan interval, so a wake would scan in this time.
IDLE_CHECK_SECONDS = 0.8


def test_other_data_keeps_the_notifier_asleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not scan after a commit that changed no session, and scan after a session change."""
    changes = ChangeSignal()
    notifier = Notifier(Mock(changes=changes))
    scanned = Event()
    scan = Mock(side_effect=scanned.set)
    monkeypatch.setattr(notifier, "scan", scan)
    with running_worker(notifier.run, notifier.stop) as worker:
        assert scanned.wait(1)
        scanned.clear()
        changes.publish(STORE_CHANGE)
        changes.publish(APPLICATION_CHANGE)
        assert not scanned.wait(IDLE_CHECK_SECONDS)
        changes.publish(Change(frozenset((SessionId("changed"),))))
        assert scanned.wait(1)
    assert scan.call_count == EXPECTED_SCANS
    assert not worker.is_alive()
