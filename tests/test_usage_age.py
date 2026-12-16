# Copyright (c) 2026 Zhambyl Yermagambet
"""Check when the usage rows of a harness are old, so that the next request reads them again."""

import time
from dataclasses import replace
from typing import TYPE_CHECKING

from harness.registry import HarnessRegistry
from harness.services.usage import HarnessUsageService
from tests import canonical_foundation_components as foundation_components, foundation_dependencies
from tests.foundation_test_reactions import example_plugin
from tests.harness_names import CODEX_HARNESS
from tests.usage_test_support import CountingUsage, FakeClock

if TYPE_CHECKING:
    from domain.ids import HarnessName

ONE_MINUTE = 60.0
ONE_HOUR = 3600.0
IGNORED_TRANSLATION = foundation_components.raw_events.TranslationResult(
    (), foundation_dependencies.domain.domain_records.RecordedTranslationDecision.IGNORED_NONSEMANTIC,
)


def _service(clock: FakeClock, reader: CountingUsage) -> HarnessUsageService:
    registry = HarnessRegistry()
    registry.register(replace(example_plugin(IGNORED_TRANSLATION, name=reader.harness), usage=reader))
    return HarnessUsageService(registry, frozenset, clock)


def test_age_is_in_wall_time() -> None:
    """The rows from before a sleep of the computer are old after it.

    On macOS, monotonic time stops while the computer sleeps. The harness
    caches also measure their age in wall time.
    """
    service = HarnessUsageService(HarnessRegistry(), frozenset)

    assert service.reader.clock is time.time


def test_clock_that_goes_back_starts_a_read() -> None:
    """A negative age means that the rows are of no known age."""
    clock = FakeClock()
    reader = CountingUsage(CODEX_HARNESS)
    service = _service(clock, reader)
    service.read()

    clock.now -= ONE_HOUR
    service.read()

    assert reader.reads == 1 + 1


def test_window_reset_starts_one_read() -> None:
    """A limit window that resets after the read makes the rows old at once, also for an idle harness."""
    clock = FakeClock()
    reader = CountingUsage(CODEX_HARNESS, resets_at=clock.now + ONE_MINUTE)
    service = _service(clock, reader)
    service.read()

    clock.now += ONE_MINUTE
    service.read()
    # The second read gave the same reset time, which was then in the past,
    # so it starts no more reads.
    clock.now += ONE_MINUTE
    service.read()

    assert reader.reads == 1 + 1


def test_disabled_harness_never_runs_a_usage_probe() -> None:
    """Apply selection changes even while the worker has a cached value."""
    clock = FakeClock()
    reader = CountingUsage(CODEX_HARNESS)
    registry = HarnessRegistry()
    registry.register(replace(example_plugin(IGNORED_TRANSLATION, name=reader.harness), usage=reader))
    hidden: tuple[HarnessName, ...] = (CODEX_HARNESS,)
    service = HarnessUsageService(registry, frozenset, clock, lambda: hidden)
    assert service.read() == ()
    assert reader.reads == 0
    hidden = ()
    assert service.read()
    hidden = (CODEX_HARNESS,)
    assert service.read() == ()
    assert reader.reads == 1
