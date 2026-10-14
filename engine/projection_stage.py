# Copyright (c) 2026 Zhambyl Yermagambet
"""Run extension projections after the core reaction drain."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.work_queue import WorkKind
from engine import stage_continuation
from engine.extension_health_stage import stage_health
from extensions.core_projection_transforms import core_transforms

PROJECTION_SCOPE_LIMIT = 100
CONTINUATION_KEY = "projection continuation"
REBUILD_CONTINUATION_KEY = "projection rebuild continuation"

if TYPE_CHECKING:
    from engine.sessiondata.contract import CoreChangeTransform
    from engine.worker import EngineWorker
    from extensions.processing_contract import ExtensionProcessingBatch


def project(engine_worker: EngineWorker, sources: ExtensionProcessingBatch | None) -> None:
    """Project one bounded page for every enabled projector package, and continue while work remains."""
    projections = engine_worker.extension_services.projections
    if sources is None or projections is None:
        return
    health = stage_health(engine_worker, "extension projection")
    read = projections.run_selected(sources.packages, PROJECTION_SCOPE_LIMIT, health)
    stage_continuation.continue_stage(engine_worker.work_queue, WorkKind.CANONICAL, CONTINUATION_KEY, worked=read > 0)


def core_transform(
    engine_worker: EngineWorker, sources: ExtensionProcessingBatch | None,
) -> CoreChangeTransform | None:
    """Build the core row transform of this batch's enabled projection transforms.

    Returns:
        The transform, or None with no batch, no projection pass, or no transform package.

    """
    projections = engine_worker.extension_services.projections
    if sources is None or projections is None:
        return None
    return core_transforms(sources.packages, stage_health(engine_worker, "extension core transform"))


def rebuild(engine_worker: EngineWorker, sources: ExtensionProcessingBatch | None) -> None:
    """Advance building projection generations by one bounded pass, and continue while work remains."""
    rebuilds = engine_worker.extension_services.projection_rebuild
    if sources is None or rebuilds is None:
        return
    read = rebuilds.build_pending(sources.packages, stage_health(engine_worker, "extension projection rebuild"))
    stage_continuation.continue_stage(
        engine_worker.work_queue, WorkKind.CANONICAL, REBUILD_CONTINUATION_KEY, worked=read > 0,
    )
