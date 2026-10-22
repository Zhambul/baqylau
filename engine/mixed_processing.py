# Copyright (c) 2026 Zhambyl Yermagambet
"""Yield mixed raw work between complete originals and request an explicit continuation."""

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

from core.work_queue import WorkKind, WorkQueue
from engine import stage_continuation
from extensions.interpretation_contract import CoreInterpretation
from extensions.processing_contract import INTERPRETATION_BATCH_SIZE, ExtensionProcessingBatch

MIXED_SECONDS = 1.0
CONTINUATION_KEY = "mixed raw continuation"


@dataclass(frozen=True)
class ProcessingSlice:
    """Check elapsed time only where a complete original can safely yield."""

    expires_at: float

    def expired(self) -> bool:
        """Check the monotonic end of this processing interval.

        Returns:
            True when no new original should start in this interval.

        """
        return monotonic() >= self.expires_at


def read_mixed(
    batch: ExtensionProcessingBatch, core: CoreInterpretation, work_queue: WorkQueue, stopped: Callable[[], bool],
    seconds: float = MIXED_SECONDS,
) -> bool:
    """Process at most one bounded page before reactions and runtime publication.

    This cooperative interval cannot interrupt a worker call or transaction.
    One completed original can exceed it. Timed yield starts only after
    the first original so that a slow page read cannot prevent progress.

    A page that was not full, with no yield, read all the pending input. A
    later commit of input puts its own raw notice, so only a full page or a
    yield asks for one more pass. Before, each page that did work asked for
    one more pass, and that pass found no input: about one empty pass for
    each raw event while an agent works.

    Returns:
        True when the page did work, so more input can wait.

    """
    interval = ProcessingSlice(monotonic() + seconds)
    completed = batch.interpret_pending(core, stopped, yield_requested=interval.expired)
    pending = not stopped() and completed > 0
    more = pending and (completed >= INTERPRETATION_BATCH_SIZE or interval.expired())
    stage_continuation.continue_stage(work_queue, WorkKind.RAW, CONTINUATION_KEY, worked=more)
    return pending
