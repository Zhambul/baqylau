# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide usage service test fixtures."""

from dataclasses import replace
from decimal import Decimal
from threading import Event

from domain.ids import HarnessName
from harness.contract import HarnessUsage
from harness.models.usage import UsageRow, UsageWindow, UsageWindowScope

READS_BEFORE_STOP = 2
START_TIME = 1000.0
FIVE_HOURS = 300
GOOD_WINDOW = UsageWindow(
    key="five_hour", label="5h", used_percent=Decimal(10), resets_at=None, duration_minutes=FIVE_HOURS,
    scope=UsageWindowScope.ACCOUNT, model_name=None,
)


class RecordingUsageSource:
    """Return configured usage rows and count reads."""

    def __init__(self, rows: tuple[UsageRow, ...] = ()) -> None:
        """Initialize the source."""
        self.rows = rows
        self.calls = 0

    def read(self) -> tuple[UsageRow, ...]:
        """Read the configured usage rows.

        Returns:
            The configured rows.

        """
        self.calls += 1
        return self.rows


class UsageRetryStop(Event):
    """Stop a usage loop after its successful retry."""

    def __init__(self, source: RecordingUsageSource) -> None:
        """Initialize the stop signal."""
        super().__init__()
        self.source = source
        self.delays: list[float | None] = []
        self.stopped = False

    def is_set(self) -> bool:
        """Check if the loop must stop.

        Returns:
            True when the retry read is complete.

        """
        return self.stopped

    def wait(self, timeout: float | None = None) -> bool:
        """Record one delay and update the stop state.

        Returns:
            True when the retry read is complete.

        """
        self.delays.append(timeout)
        self.stopped = self.source.calls >= READS_BEFORE_STOP
        return self.stopped


class FirstReadFailureUsageSource(RecordingUsageSource):
    """Fail the first usage read and then return configured rows."""

    def read(self) -> tuple[UsageRow, ...]:
        """Read rows after one transient failure.

        Returns:
            The configured rows after the first call.

        Raises:
            RuntimeError: On the first call.

        """
        self.calls += 1
        if self.calls == 1:
            message = "transient probe failure"
            raise RuntimeError(message)
        return self.rows


class FakeClock:
    """Return a time that the test sets."""

    def __init__(self) -> None:
        """Start at a fixed time."""
        self.now = START_TIME

    def __call__(self) -> float:
        """Return the current time.

        Returns:
            The current time.

        """
        return self.now


class ClockWake(Event):
    """Move the fake clock at each wait of the usage loop, and stop the loop at an end time."""

    def __init__(self, clock: FakeClock, stop: Event, seconds: float) -> None:
        """Initialize the wait."""
        super().__init__()
        self.clock = clock
        self.stop = stop
        self.end = clock.now + seconds
        self.timed_waits = 0

    def wait(self, timeout: float | None = None) -> bool:
        """Move the clock by the wait time.

        A wait with no timeout ends only when a consumer comes. The test has
        no consumer during the wait, so the clock moves to the end time.

        Returns:
            False, because no consumer wakes the loop during the wait.

        """
        if timeout is None:
            self.clock.now = max(self.clock.now, self.end)
        else:
            self.timed_waits += 1
            self.clock.now += timeout
        if self.clock.now >= self.end:
            self.stop.set()
        return False


class CountingUsage(HarnessUsage):
    """Count the reads of one harness: each read starts one harness process."""

    def __init__(self, harness: HarnessName, *, good: bool = True, resets_at: float | None = None) -> None:
        """Initialize the reader. Each read gives the same reset time of the limit window."""
        self.harness = harness
        self.good = good
        self.resets_at = resets_at
        self.reads = 0

    def read(self) -> tuple[UsageRow, ...]:
        """Return one row, with limit windows or with an error.

        Returns:
            One row.

        """
        self.reads += 1
        return (
            UsageRow(
                harness=self.harness, account_id=None, display_name=str(self.harness), switchable=False,
                default_for_launch=False, plan=None,
                windows=(replace(GOOD_WINDOW, resets_at=self.resets_at),) if self.good else (),
                scheduling_score=None, scheduling_allowed=False, limit=None, authentication_error=None,
                collection_error=None if self.good else "probe failed",
            ),
        )


class RaisingUsage(CountingUsage):
    """Count the reads of one harness, and fail each read with an exception."""

    def read(self) -> tuple[UsageRow, ...]:
        """Fail the read.

        Raises:
            RuntimeError: Always.

        """
        self.reads += 1
        message = "probe crashed"
        raise RuntimeError(message)
