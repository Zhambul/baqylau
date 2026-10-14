# Copyright (c) 2026 Zhambyl Yermagambet
"""Try a hook write again after a locked database, because the hook already has its reply."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from harness.hooks import recorder as hook_recorder
from repository.errors import StoreBusyError
from tests import foundation_test_events
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from collections.abc import Sequence

    import pytest

    from harness.models.raw_events import RawEvent

ANSWERED = "answered"
SHORT_WAIT_SECONDS = 0.01
CLOSE_LIMIT_SECONDS = 5


class _LockedWriter:
    """Fail as a locked database does, then write."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.written: list[str] = []

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        if self.failures:
            self.failures -= 1
            message = "database is locked"
            raise RuntimeError(message)
        self.written.extend(event.raw_event_id for event in raw_events)


def test_locked_database_keeps_the_delivery() -> None:
    """A write that waited for a locked database is tried again.

    The hook already has its reply, and it has no file to read again, so a
    dropped delivery is lost.
    """
    writer = _LockedWriter(failures=2)
    audit = foundation_test_events.RecordingAudit()
    recorder = hook_recorder.OrderedHookRecorder(writer, audit)
    recorder.record(_delivery())

    recorder.close()

    assert writer.written == [ANSWERED]
    assert not audit.errors


class _BusyStore:
    """Stay busy for a number of writes, as a store does while another writer holds it."""

    def __init__(self, busy_writes: int | None) -> None:
        self.busy_writes = busy_writes
        self.written: list[str] = []

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        if self.busy_writes is None or self.busy_writes:
            if self.busy_writes:
                self.busy_writes -= 1
            message = "database is locked"
            raise StoreBusyError(message)
        self.written.extend(event.raw_event_id for event in raw_events)


def test_long_busy_store_keeps_the_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    """A store that stays busy for longer than the write attempts gets the delivery when it is free.

    The deliveries after the head wait for the same lock, so a drop gives no
    gain, and the hook has no file to read again.
    """
    monkeypatch.setattr(hook_recorder, "BUSY_RETRY_SECONDS", SHORT_WAIT_SECONDS)
    store = _BusyStore(busy_writes=hook_recorder.WRITE_ATTEMPTS + 1)
    audit = foundation_test_events.RecordingAudit()
    recorder = hook_recorder.OrderedHookRecorder(store, audit)
    recorder.record(_delivery())

    recorder.flush()
    recorder.close()

    assert store.written == [ANSWERED]
    assert not audit.errors


def test_close_stops_waiting_for_a_busy_store() -> None:
    """A store that never becomes free does not stop the daemon. The close audits the delivery."""
    store = _BusyStore(busy_writes=None)
    audit = foundation_test_events.RecordingAudit()
    recorder = hook_recorder.OrderedHookRecorder(store, audit)
    recorder.record(_delivery())
    closing = threading.Thread(target=recorder.close)

    closing.start()
    closing.join(CLOSE_LIMIT_SECONDS)

    assert not closing.is_alive()
    assert len(audit.errors) == 1


def _delivery() -> tuple[RawEvent, ...]:
    return (raw_event({}, harness=CLAUDE_CODE_HARNESS, source_type="hook", raw_event_id=ANSWERED),)
