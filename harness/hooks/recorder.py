# Copyright (c) 2026 Zhambyl Yermagambet
"""Write hook raw events in arrival order, after the hook has its reply.

A harness waits for each hook, and a hook waited for its raw events to be
written. That write waits for the engine's write lock, so a hook took about
100 ms and up to seconds, and a Chrome approval waited for two hooks. Now the
daemon replies first, and one thread writes the deliveries in the order they
came. Deliveries that wait together are written in one transaction.

The hook already has its reply, so a dropped delivery is lost. A busy store
is tried again until the write occurs: the deliveries after the head wait for
the same lock, so a drop gives no gain.
"""

from __future__ import annotations

import queue
import threading
from typing import TYPE_CHECKING, Protocol

from audit.harness_documents import HarnessErrorAudit
from repository.errors import EventIdentityConflictError, StoreBusyError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from audit.failures import ErrorRecorder
    from harness.models.raw_events import RawEvent

HOOK_WRITE = "hook delivery"
# A write that fails for a reason other than a busy store is tried this number
# of times. Then it is audited and dropped, so that it does not stop the hooks
# after it.
WRITE_ATTEMPTS = 6
# The time between two tries of a write to a busy store. Each try also waits
# for the busy timeout of the store.
BUSY_RETRY_SECONDS = 1.0
# The deliveries that can wait while the store stays busy. A hook has about
# 1.5 KB, and at most about 300 hooks come in one minute.
MAX_WAITING_DELIVERIES = 10_000


class RawEventWriter(Protocol):
    """Write raw events in one transaction."""

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        """Write raw events."""
        ...


class OrderedHookRecorder(RawEventWriter):
    """Write each hook delivery's raw events on one thread, in arrival order."""

    def __init__(self, raw_event_writer: RawEventWriter, error_recorder: ErrorRecorder) -> None:
        """Start the writer thread."""
        self._raw_events = raw_event_writer
        self._audit = error_recorder
        # None asks the writer to stop after the deliveries before it.
        self._deliveries: queue.Queue[tuple[RawEvent, ...] | None] = queue.Queue(MAX_WAITING_DELIVERIES)
        self._closing = threading.Event()
        self._writer = threading.Thread(target=self._write_until_closed, name="baqylau-hook-recorder", daemon=True)
        self._writer.start()

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        """Queue one delivery's raw events, and return before they are written."""
        if not raw_events:
            return
        try:
            self._deliveries.put_nowait(tuple(raw_events))
        except queue.Full:
            failure = HarnessErrorAudit(harness=raw_events[0].harness, error="hook queue full")
            self._audit.error("", HOOK_WRITE, failure)

    def flush(self) -> None:
        """Wait until each delivery that was queued before this call is written."""
        self._deliveries.join()

    def close(self) -> None:
        """Write the queued deliveries, then stop the writer.

        A busy store does not stop the close: each delivery that waits for it
        is audited and dropped.
        """
        self._closing.set()
        self._deliveries.put(None)
        self._writer.join()

    def _write_until_closed(self) -> None:
        closed = False
        while not closed:
            batch = [self._deliveries.get()]
            batch.extend(self._waiting())
            deliveries = [delivery for delivery in batch if delivery is not None]
            closed = len(deliveries) < len(batch)
            self._write(deliveries)
            for _ in batch:
                self._deliveries.task_done()

    def _waiting(self) -> list[tuple[RawEvent, ...] | None]:
        waiting: list[tuple[RawEvent, ...] | None] = []
        while True:
            try:
                waiting.append(self._deliveries.get_nowait())
            except queue.Empty:
                return waiting

    def _write(self, deliveries: list[tuple[RawEvent, ...]]) -> None:
        """Write the deliveries together, or each alone when one of them fails.

        A delivery that fails alone, for example a raw event id that came again
        with different bytes, is audited, and the others are still written.
        """
        if not deliveries:
            return
        error = _record(
            self._raw_events,
            [raw_event for delivery in deliveries for raw_event in delivery],
            self._closing,
        )
        if error is None:
            return
        if len(deliveries) > 1 and not isinstance(error, StoreBusyError):
            for delivery in deliveries:
                self._write([delivery])
            return
        for delivery in deliveries:
            failure = HarnessErrorAudit(harness=delivery[0].harness, error=repr(error))
            self._audit.error("", HOOK_WRITE, failure)


def _record(
    raw_event_writer: RawEventWriter,
    raw_events: list[RawEvent],
    closing: threading.Event,
) -> Exception | None:
    """Write the raw events, and try again after an error that can go away.

    A busy store is tried again until the write occurs or the recorder
    closes. A reused raw event id with different bytes does not go away, so
    it is not tried again.

    Returns:
        None after a write, or the last error.

    """
    error: Exception | None = None
    failures = 0
    while failures < WRITE_ATTEMPTS:
        error = _record_once(raw_event_writer, raw_events)
        if error is None or isinstance(error, EventIdentityConflictError):
            return error
        if not isinstance(error, StoreBusyError):
            failures += 1
        elif closing.wait(BUSY_RETRY_SECONDS):
            return error
    return error


def _record_once(raw_event_writer: RawEventWriter, raw_events: list[RawEvent]) -> Exception | None:
    try:
        raw_event_writer.record(raw_events)
    except Exception as failure:  # noqa: BLE001 -- A failed write must not stop the writer; it is audited.
        return failure
    return None
