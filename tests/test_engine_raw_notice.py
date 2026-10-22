# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that raw input that an earlier stage of a pass writes joins that pass."""

from __future__ import annotations

from dataclasses import dataclass, field
from unittest.mock import Mock

from audit.failures import CoalescingFailureRecorder
from core.work_queue import WorkKind, WorkQueue
from engine.work_batch import EngineWorkBatch

CHECK_KEY = "test check"


@dataclass
class _Stages:
    """Record the stages of a pass; one stage writes raw input."""

    queue: WorkQueue
    writer: WorkKind
    ran: list[WorkKind] = field(default_factory=list)

    def run(self, pending: set[WorkKind]) -> None:
        batch = EngineWorkBatch(self.queue, Mock(spec=CoalescingFailureRecorder))
        batch.run(pending, bool, self.stage)

    def stage(self, work_kind: WorkKind) -> None:
        self.ran.append(work_kind)
        if work_kind is self.writer:
            self.queue.put(WorkKind.RAW)


def _left(queue: WorkQueue) -> set[WorkKind]:
    """Read the notices that wait after the pass.

    Returns:
        The stages with a notice.

    """
    queue.schedule(WorkKind.RETENTION, 0, key=CHECK_KEY)
    return queue.take() - {WorkKind.RETENTION}


def test_source_input_joins_the_pass() -> None:
    """The raw stage reads the input that the source stage recorded, and leaves no notice for an empty pass."""
    stages = _Stages(WorkQueue(), WorkKind.SOURCES)
    stages.run({WorkKind.SOURCES})
    assert stages.ran == [WorkKind.SOURCES, WorkKind.RAW]
    assert not _left(stages.queue)


def test_later_input_keeps_its_notice() -> None:
    """Input that commits after the raw stage started to read wakes the next pass."""
    stages = _Stages(WorkQueue(), WorkKind.RAW)
    stages.run({WorkKind.RAW})
    assert _left(stages.queue) == {WorkKind.RAW}
