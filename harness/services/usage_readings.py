# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the plan limits of each harness only when its last value is old.

A read starts a harness process. While no session of the harness runs here, its
account changes slowly, so its good value stays current for a longer time. A
failed read waits longer after each failure. A limit window that resets after
the read makes the value old at once.

The age of a value is in wall time, as in the caches of the harnesses. On
macOS, monotonic time stops while the computer sleeps, so it does not make the
rows from before a sleep old.
"""

import math
from collections.abc import Callable, Collection
from typing import Protocol

from domain.ids import HarnessName
from domain.preferences import HiddenHarnesses
from harness.contract import HarnessUsage
from harness.models.usage import UsageRow
from harness.registry import HarnessRegistry

RUNNING_SECONDS = 120.0
IDLE_SECONDS = 900.0
# The wait after the first, the second, the third, and each later failed read.
RETRY_SECONDS = (5.0, 30.0, 120.0, 600.0)

type RunningHarnesses = Callable[[], Collection[HarnessName]]


class UsageSource(Protocol):
    """Represent usage source."""

    def read(self) -> tuple[UsageRow, ...]:
        """Return read."""
        ...


class HarnessReading:
    """The last rows of one harness, and the failed reads after its last good read."""

    def __init__(self, harness: HarnessName, harness_usage: HarnessUsage) -> None:
        """Start with no rows, so that the first request reads the harness."""
        self.harness = harness
        self.harness_usage = harness_usage
        self.rows: tuple[UsageRow, ...] = ()
        self.read_at = -math.inf
        self.failures = 0

    def current(self, now: float, *, running: bool) -> tuple[UsageRow, ...]:
        """Return the rows, and read them again first when they are old.

        Returns:
            The rows of the harness.

        """
        if not self._current_at(now, running=running):
            self._collect(now)
        return self.rows

    def _current_at(self, now: float, *, running: bool) -> bool:
        # A negative age means that the wall clock went back.
        if not 0 <= now - self.read_at < self._wait(running=running):
            return False
        # A reset that was already in the past at the read does not count, so
        # rows that keep a past reset time do not start a read at each request.
        return not any(
            window.has_reset(now) and not window.has_reset(self.read_at)
            for row in self.rows
            for window in row.windows
        )

    def _wait(self, *, running: bool) -> float:
        if self.failures:
            return RETRY_SECONDS[min(self.failures, len(RETRY_SECONDS)) - 1]
        return RUNNING_SECONDS if running else IDLE_SECONDS

    def _collect(self, now: float) -> None:
        self.read_at = now
        try:
            rows = _checked_rows(self.harness_usage, self.harness)
        except Exception:
            # An exception is also a failed read, so the next read waits too.
            self.failures += 1
            raise
        self.rows = rows
        if all(map(_good, rows)):
            self.failures = 0
        else:
            self.failures += 1


class HarnessUsageReader(UsageSource):
    """Read the rows of each harness when they are old."""

    def __init__(
        self,
        harness_registry: HarnessRegistry,
        running_harnesses: RunningHarnesses,
        clock: Callable[[], float],
        hidden_harnesses: HiddenHarnesses = tuple,
    ) -> None:
        """Keep one reading for each harness that reports plan limits.

        ``clock`` gives the wall time in seconds.
        """
        self.running_harnesses = running_harnesses
        self.hidden_harnesses = hidden_harnesses
        self.clock = clock
        self.readings = tuple(
            HarnessReading(plugin.harness_info.name, plugin.usage)
            for plugin in harness_registry.plugins()
            if plugin.usage is not None
        )

    def read(self) -> tuple[UsageRow, ...]:
        """Return the rows of all harnesses.

        Returns:
            The rows of all harnesses.

        """
        running = self.running_harnesses()
        # Each harness reads the clock just before its own read: a harness
        # cache that starts its age at the same time then expires in step.
        return tuple(
            row
            for reading in self.readings
            if reading.harness not in self.hidden_harnesses()
            for row in reading.current(self.clock(), running=reading.harness in running)
        )


def _checked_rows(harness_usage: HarnessUsage, harness: HarnessName) -> tuple[UsageRow, ...]:
    rows = harness_usage.read()
    if any(row.harness != harness for row in rows):
        message = "usage row harness does not match its plugin"
        raise ValueError(message)
    return rows


def _good(usage_row: UsageRow) -> bool:
    if usage_row.collection_error or usage_row.authentication_error:
        return False
    # A row with no limit windows has no value, also when it has no error.
    return bool(usage_row.windows)
