# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the raw interpretation going when the other stages of the engine are slow.

Live, a slow disk made each pass of the other stages take about 24 s. The raw
stage had a fixed 1 s interval, so it wrote one verdict for each pass, and
the backlog grew for 15 minutes.
"""

from collections.abc import Callable
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from core import work_queue
from engine import mixed_processing, work_batch
from extensions.interpretation_contract import CoreInterpretation
from extensions.processing_contract import ExtensionProcessing, ExtensionProcessingBatch
from tests.extension_host import source_engine_fixture as engines, source_processing_fixture as sources

SLOW_REACTION_SECONDS = 10.0
ORIGINAL_SECONDS = 1.0
BACKLOG = 100
CLOCK_NAME = "monotonic"


class SlowBacklog:
    """Act like `interpret_pending`: one original, then a yield check after each one."""

    def __init__(self, clock: sources.SourceClock) -> None:
        """Start with no verdict."""
        self.clock = clock
        self.verdicts = 0

    def interpret_pending(
        self,
        _core: CoreInterpretation,
        _stopped: Callable[[], bool],
        *,
        yield_requested: Callable[[], bool],
    ) -> int:
        """Interpret originals until the interval ends.

        Returns:
            The number of verdicts.

        """
        completed = 0
        for _ in range(BACKLOG):
            if completed and yield_requested():
                break
            self.clock.now += ORIGINAL_SECONDS
            completed += 1
        self.verdicts += completed
        return completed

    def verdicts_in_pass(self, engine: engines.EngineCase) -> int:
        """Run one raw notice.

        Returns:
            The verdicts of this pass.

        """
        before = self.verdicts
        engine.run({work_queue.WorkKind.RAW})
        return self.verdicts - before


def test_slow_stages_share_time_with_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    """After one slow pass, the raw stage gets as much time as the other stages took."""
    backlog, engine = _engine(monkeypatch)
    engine.reactions.drain.side_effect = lambda *_args: _advance(backlog.clock, SLOW_REACTION_SECONDS)

    passes = [backlog.verdicts_in_pass(engine) for _ in range(3)]

    assert passes == [1, 10, 10]


def test_fast_stages_keep_the_short_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    """With fast other stages, the raw stage yields after its usual interval."""
    backlog, engine = _engine(monkeypatch)

    passes = [backlog.verdicts_in_pass(engine) for _ in range(2)]

    assert passes == [1, 1]


def _engine(monkeypatch: pytest.MonkeyPatch) -> tuple[SlowBacklog, engines.EngineCase]:
    clock = sources.SourceClock()
    monkeypatch.setattr(mixed_processing, CLOCK_NAME, clock)
    monkeypatch.setattr(work_batch, CLOCK_NAME, clock)
    backlog = SlowBacklog(clock)
    batch = Mock(spec=ExtensionProcessingBatch, interpret_pending=Mock(side_effect=backlog.interpret_pending))
    processing = Mock(spec=ExtensionProcessing, capture_batch=Mock(return_value=nullcontext(batch)))
    return backlog, engines.engine(monkeypatch, processing)


def _advance(clock: sources.SourceClock, seconds: float) -> None:
    clock.now += seconds
