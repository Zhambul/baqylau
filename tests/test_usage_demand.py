# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that usage reads start harness processes only while a consumer needs the rows."""

from collections.abc import Collection
from dataclasses import replace
from threading import Event

from domain.ids import HarnessName
from harness.registry import HarnessRegistry
from harness.services.usage import HarnessUsageService
from harness.services.usage_state import ApplicationUsageState
from tests import canonical_foundation_components as foundation_components, foundation_dependencies
from tests.foundation_test_reactions import example_plugin
from tests.harness_names import CLAUDE_CODE_HARNESS, CODEX_HARNESS, OPENCODE_HARNESS
from tests.usage_test_support import ClockWake, CountingUsage, FakeClock, RaisingUsage

TEN_MINUTES = 600.0
ONE_HOUR = 3600.0
ONE_TICK = 5.0
RUNNING_READS_IN_TEN_MINUTES = 5
FAILED_READS_IN_TEN_MINUTES = 4
# One timed wait each 5 s while the 60 s demand of one read lasts.
DEMAND_TIMED_WAITS = 12
IGNORED_TRANSLATION = foundation_components.raw_events.TranslationResult(
    (), foundation_dependencies.domain.domain_records.RecordedTranslationDecision.IGNORED_NONSEMANTIC,
)


def _state(
    clock: FakeClock, readers: tuple[CountingUsage, ...], running: Collection[HarnessName] = (),
) -> ApplicationUsageState:
    registry = HarnessRegistry()
    for reader in readers:
        registry.register(replace(example_plugin(IGNORED_TRANSLATION, name=reader.harness), usage=reader))
    return ApplicationUsageState(HarnessUsageService(registry, lambda: running, clock), clock=clock)


def _run(state: ApplicationUsageState, clock: FakeClock, seconds: float) -> ClockWake:
    stop = Event()
    wake = ClockWake(clock, stop, seconds)
    state.demand.wake = wake
    state.run(stop)
    return wake


def test_no_consumer_starts_no_probe() -> None:
    """With no stream and no reader, no harness process starts and the worker has no timer."""
    clock = FakeClock()
    readers = (CountingUsage(CLAUDE_CODE_HARNESS), CountingUsage(CODEX_HARNESS), CountingUsage(OPENCODE_HARNESS))
    state = _state(clock, readers, (CLAUDE_CODE_HARNESS,))

    wake = _run(state, clock, TEN_MINUTES)

    assert [reader.reads for reader in readers] == [0, 0, 0]
    assert not wake.timed_waits


def test_watched_rows_follow_the_harness_state() -> None:
    """While a stream shows the rows, a running harness is read each 2 min and an idle one each 15 min."""
    clock = FakeClock()
    running = CountingUsage(CLAUDE_CODE_HARNESS)
    idle = CountingUsage(CODEX_HARNESS)
    state = _state(clock, (running, idle), (CLAUDE_CODE_HARNESS,))

    with state.watching():
        _run(state, clock, TEN_MINUTES)

    assert (running.reads, idle.reads) == (RUNNING_READS_IN_TEN_MINUTES, 1)
    assert {row.harness for row in state.usage_rows()} == {CLAUDE_CODE_HARNESS, CODEX_HARNESS}


def test_failed_reads_back_off() -> None:
    """A failed read waits 5 s, then 30 s, then 2 min, then 10 min."""
    clock = FakeClock()
    failing = CountingUsage(CODEX_HARNESS, good=False)
    crashing = RaisingUsage(OPENCODE_HARNESS)
    state = _state(clock, (failing, crashing), (CODEX_HARNESS, OPENCODE_HARNESS))

    with state.watching():
        _run(state, clock, TEN_MINUTES)

    # The reads are at 0 s, 5 s, 35 s, and 155 s. The next read is at 755 s.
    assert (failing.reads, crashing.reads) == (FAILED_READS_IN_TEN_MINUTES, FAILED_READS_IN_TEN_MINUTES)


def test_new_consumer_gets_fresh_rows_at_once() -> None:
    """A reader after a long idle time wakes the worker, and the next tick reads the old rows again."""
    clock = FakeClock()
    reader = CountingUsage(CODEX_HARNESS)
    state = _state(clock, (reader,))
    state.usage_rows()
    wake = _run(state, clock, ONE_HOUR)
    assert reader.reads == 1
    assert wake.timed_waits == DEMAND_TIMED_WAITS

    state.usage_rows()
    assert state.demand.wake.is_set()
    _run(state, clock, ONE_TICK)

    assert reader.reads == 1 + 1
