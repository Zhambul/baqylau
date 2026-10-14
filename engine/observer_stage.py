# Copyright (c) 2026 Zhambyl Yermagambet
"""Run extension observers after the projection stage."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.work_queue import WorkKind
from engine import stage_continuation
from engine.extension_health_stage import stage_health

OBSERVER_SCOPE_LIMIT = 100
SCHEDULE_LIMIT = 100
CONTINUATION_KEY = "observer continuation"

if TYPE_CHECKING:
    from engine.worker import EngineWorker
    from extensions.processing_contract import ExtensionProcessingBatch


def observe(engine_worker: EngineWorker, sources: ExtensionProcessingBatch | None) -> None:
    """Accept observer jobs for one bounded page of new facts, then schedule every accepted job.

    The pass continues while it reads facts. An owner at its open-job limit
    reads nothing; the end of one of its jobs starts the stage again.
    """
    observers = engine_worker.extension_services.observers
    if sources is None or observers is None:
        return
    health = stage_health(engine_worker, "extension observer")
    read = observers.run_selected(sources.packages, OBSERVER_SCOPE_LIMIT, health)
    stage_continuation.continue_stage(engine_worker.work_queue, WorkKind.CANONICAL, CONTINUATION_KEY, worked=read > 0)
    scheduler = engine_worker.extension_services.jobs
    if scheduler is not None:
        scheduler.submit_accepted(SCHEDULE_LIMIT)
