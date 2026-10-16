# Copyright (c) 2026 Zhambyl Yermagambet
"""The application's current copy of the plan limits.

A read of the rows starts harness processes. So the state reads only while a
consumer needs the rows, and with no consumer no harness process starts.
"""

import contextlib
import math
import threading
import time
from collections.abc import Callable, Iterator

from harness.models.usage import UsageRow
from harness.services.usage import configured_seconds
from harness.services.usage_readings import UsageSource

USAGE_REFRESH_SECONDS = 5.0
USAGE_INITIAL_DELAY_VARIABLE = "BAQYLAU_USAGE_INITIAL_DELAY_SECONDS"
USAGE_REFRESH_VARIABLE = "BAQYLAU_USAGE_REFRESH_SECONDS"
# A reader that asks for the rows keeps them fresh for this time.
USAGE_DEMAND_SECONDS = 60.0


class UsageDemand:
    """Know whether a consumer needs the rows now.

    A consumer is a stream that shows the rows, or a reader that asked for them
    in the last ``USAGE_DEMAND_SECONDS``.
    """

    def __init__(self, clock: Callable[[], float]) -> None:
        """Start with no consumer."""
        self.clock = clock
        # Set when a consumer starts to need the rows, and to stop the worker.
        self.wake = threading.Event()
        self._lock = threading.Lock()
        self._watchers = 0
        self._asked_at = -math.inf

    def ask(self) -> None:
        """Record that a reader needs the rows now."""
        with self._lock:
            self._ask()

    @contextlib.contextmanager
    def watching(self) -> Iterator[None]:
        """Record a consumer for the time of the context.

        Yields:
            Control to the consumer.

        """
        with self._lock:
            self._ask()
            self._watchers += 1
        try:
            yield
        finally:
            with self._lock:
                self._watchers -= 1

    def wanted(self) -> bool:
        """Return True while a consumer needs the rows.

        Returns:
            True while a stream shows the rows or a reader asked for them recently.

        """
        with self._lock:
            return self._wanted(self.clock())

    def _ask(self) -> None:
        now = self.clock()
        if not self._wanted(now):
            self.wake.set()
        self._asked_at = now

    def _wanted(self, now: float) -> bool:
        return self._watchers > 0 or now - self._asked_at < USAGE_DEMAND_SECONDS


class ApplicationUsageState:
    """The application's current usage rows, refreshed outside request handling."""

    def __init__(
        self,
        usage_source: UsageSource,
        initial_delay_seconds: float = 0,
        refresh_seconds: float = USAGE_REFRESH_SECONDS,
        changed: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize the object."""
        self.source = usage_source
        self.initial_delay_seconds = initial_delay_seconds
        self.refresh_seconds = refresh_seconds
        self.changed = changed
        # The clock measures only the time since a request. The source measures
        # the age of the rows in wall time.
        self.demand = UsageDemand(clock)
        self._lock = threading.Lock()
        self._rows: tuple[UsageRow, ...] = ()

    @classmethod
    def configured(
        cls,
        usage_source: UsageSource,
        changed: Callable[[], None] | None = None,
    ) -> "ApplicationUsageState":
        """Return the configured.

        Returns:
            Configured.

        """
        return cls(
            usage_source,
            configured_seconds(USAGE_INITIAL_DELAY_VARIABLE, 0),
            configured_seconds(USAGE_REFRESH_VARIABLE, USAGE_REFRESH_SECONDS),
            changed,
        )

    def usage_rows(self) -> tuple[UsageRow, ...]:
        """Return the usage rows, and keep them fresh for a time.

        Returns:
            Usage rows.

        """
        self.demand.ask()
        with self._lock:
            return self._rows

    def watching(self) -> contextlib.AbstractContextManager[None]:
        """Keep the rows fresh while the caller shows them.

        Returns:
            A context that ends the watch when it closes.

        """
        return self.demand.watching()

    def refresh(self) -> tuple[UsageRow, ...]:
        """Return the refresh.

        Returns:
            Refresh.

        """
        rows = self.source.read()
        with self._lock:
            changed = rows != self._rows
            self._rows = rows
        if changed and self.changed is not None:
            self.changed()
        return rows

    def run(self, stop_event: threading.Event) -> None:
        """Refresh the rows while a consumer needs them."""
        if self.initial_delay_seconds and stop_event.wait(self.initial_delay_seconds):
            return
        while not stop_event.is_set():
            timeout = None
            if self.demand.wanted():
                # Usage is auxiliary state and native probes are external
                # processes. A failure must not stop the only refresh thread.
                # The source makes the next read of a failed harness wait.
                with contextlib.suppress(Exception):
                    self.refresh()
                timeout = self.refresh_seconds
            # With no consumer, only a new consumer or the stop makes a read
            # due, and each of them sets the wake event, so no timer is
            # necessary. The event is cleared after the wait: a consumer or a
            # stop that comes during a refresh then ends the next wait.
            self.demand.wake.wait(timeout)
            self.demand.wake.clear()

    def stop(self) -> None:
        """Release the worker wait after its stop event is set."""
        self.demand.wake.set()
