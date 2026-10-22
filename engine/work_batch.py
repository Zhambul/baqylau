# Copyright (c) 2026 Zhambyl Yermagambet
"""Drain ready stages in order and retain failed work for a known retry."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic

from audit.failures import CoalescingFailureRecorder, FailureContext
from core.work_queue import WorkKind, WorkQueue

# The stages whose input an earlier stage of the same pass can write.
_JOINING_STAGES = frozenset((WorkKind.RAW, WorkKind.CANONICAL))


def ready_stages(pending: set[WorkKind]) -> set[WorkKind]:
    """Include dependent stages once without adding a core scan to an extension deadline.

    Returns:
        The complete ordered work selection for this pass.

    """
    if WorkKind.PROCESSES in pending:
        pending.add(WorkKind.SOURCES)
    if WorkKind.SOURCES in pending:
        pending.discard(WorkKind.EXTENSION_SOURCES)
        pending.add(WorkKind.RAW)
    if WorkKind.EXTENSION_SOURCES in pending:
        pending.add(WorkKind.RAW)
    return pending


@dataclass(frozen=True)
class EngineWorkBatch:
    """Keep stage retry policy separate from the engine's resource ownership."""

    queue: WorkQueue
    failures: CoalescingFailureRecorder

    def run(
        self, pending: set[WorkKind], stopped: Callable[[], bool],
        stage: Callable[[WorkKind], None],
    ) -> None:
        """Continue unrelated stages after a failed stage while retaining its pending work."""
        for kind in WorkKind:
            if stopped() or not self._due(kind, pending):
                continue
            try:
                stage(kind)
            except Exception:  # noqa: BLE001 -- Record stage failures and retry their persisted work.
                self.retry({kind}, "engine work")

    def retry(self, pending: set[WorkKind], where: str) -> None:
        """Keep all affected stages after a failed call or runtime capture."""
        self.failures.record(where, FailureContext())
        for kind in pending:
            self.queue.schedule(kind, 1.0, key="retry")

    def _due(self, work_kind: WorkKind, pending: set[WorkKind]) -> bool:
        """Tell whether a stage runs in this pass.

        A commit of raw input puts a raw notice, and a commit of facts puts a
        canonical notice. A notice that an earlier stage of this pass put, for
        example the source stage or the raw stage, joins this pass. So the new
        input is interpreted and its facts fold at once, and they do not start
        one more pass. A pass that commits no fact runs no canonical stage.

        Returns:
            True when the stage is pending or got its notice in this pass.

        """
        if work_kind in _JOINING_STAGES:
            noticed = self.queue.take_notice(work_kind)
            return noticed or work_kind in pending
        return work_kind in pending


@dataclass
class RawShare:
    """Give raw interpretation at least the time that the other stages of the last pass took.

    One thread runs all stages. When the store is slow, each stage is slow.
    A fixed raw interval then gives one verdict for each long pass, and the
    backlog grows without limit. With this share, raw interpretation keeps
    at least about half of the engine time. `waiting` tells that the last raw
    stage left input, so a stage that can wait does not take its time.
    """

    other_seconds: float = 0
    raw_seconds: float = 0
    waiting: bool = False

    def budget(self, minimum: float) -> float:
        """Return the time for the raw stage of this pass.

        Returns:
            The minimum, or the time of the other stages of the last pass if it is longer.

        """
        return max(minimum, self.other_seconds)

    @contextmanager
    def measure_pass(self) -> Iterator[None]:
        """Measure one pass, and keep the time that its other stages took.

        Yields:
            Nothing; the pass runs in the context.

        """
        started = monotonic()
        self.raw_seconds = 0
        try:
            yield
        finally:
            self.other_seconds = monotonic() - started - self.raw_seconds

    @contextmanager
    def measure_raw(self) -> Iterator[None]:
        """Measure the raw stage of the current pass.

        Yields:
            Nothing; the raw stage runs in the context.

        """
        started = monotonic()
        try:
            yield
        finally:
            self.raw_seconds += monotonic() - started
