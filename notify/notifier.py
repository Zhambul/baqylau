# Copyright (c) 2026 Zhambyl Yermagambet
"""Publish notifications from canonical session state."""

from __future__ import annotations

import time
from contextlib import ExitStack
from typing import TYPE_CHECKING

from core.change_signal import Change
from notify.notifier_dependencies import NotifierDependencies as NotifierDependencies
from notify.notifier_models import PendingNotification as PendingNotification
from notify.notifier_processing import NOTIFICATION_RETRY_SECONDS, _NotifierRetraction

if TYPE_CHECKING:
    import threading

# Each commit that changes a session wakes the notifier. A commit of other data
# does not wake it. One scan reads all the commits of a short burst, so that a
# busy daemon does not scan after each commit.
SCAN_INTERVAL_SECONDS = 0.5


class Notifier(_NotifierRetraction):
    """Publish and deliver transitions into canonical attention states."""

    def run(self, stop: threading.Event) -> None:
        """Wait for a changed session, a delivery deadline, or a failed-delivery retry.

        A change waits until one scan interval after the start of the last scan.
        A delivery deadline does not wait.
        """
        with ExitStack() as cleanup, self._changes.subscribe_thread(Change.names_a_session) as changed:
            self._wake = changed
            cleanup.callback(setattr, self, "_wake", None)
            while not stop.is_set():
                changed.clear()
                scanned_at = time.monotonic()
                delay = self._scan_or_retry()
                deadline = None if delay is None else time.monotonic() + delay
                if stop.is_set():
                    return
                if changed.wait(delay):
                    stop.wait(_rest(scanned_at, deadline))

    def stop(self) -> None:
        """Release the worker wait after its stop event is set."""
        if self._wake is not None:
            self._wake.set()

    def _scan_or_retry(self) -> float | None:
        try:
            return self._scan_delay()
        except Exception:  # noqa: BLE001 -- Record delivery failures and keep the worker available for retries.
            self._audit.error("", "dashboard notifier")
            return NOTIFICATION_RETRY_SECONDS

    def _scan_delay(self) -> float | None:
        self.scan()
        return self._next_delay()


def _rest(scanned_at: float, deadline: float | None) -> float:
    """Return the wait before the scan of a change.

    Returns:
        The seconds until one scan interval after the last scan, or until the deadline when it comes first.

    """
    next_scan = scanned_at + SCAN_INTERVAL_SECONDS
    if deadline is not None:
        next_scan = min(next_scan, deadline)
    return max(0, next_scan - time.monotonic())
