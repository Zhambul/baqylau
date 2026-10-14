# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay one bounded page of input into a candidate history.

One replayed input can take seconds in a large database, and the live work of
the engine waits for the page. So a page ends after its last input or after
its time. It ends only after a complete input, so each page makes progress.
"""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING

from engine.interpret.replay import ReplayInterpretation

if TYPE_CHECKING:
    from extensions.interpretation_contract import CoreInterpretation
    from extensions.models.observations import StoredObservation
    from extensions.processing_contract import ExtensionProcessingBatch

REPLAY_PAGE = 100
REPLAY_SECONDS = 1.0


def replay_page(
    sources: ExtensionProcessingBatch,
    translation: CoreInterpretation,
    originals: tuple[StoredObservation, ...],
    history_revision: str,
) -> tuple[StoredObservation, ...]:
    """Replay the inputs of one page with the live translation until the page time ends.

    Returns:
        The replayed inputs, in their order.

    """
    core = ReplayInterpretation(translation)
    deadline = monotonic() + REPLAY_SECONDS
    replayed: list[StoredObservation] = []
    for original in originals:
        sources.interpret_history(original, core, history_revision)
        replayed.append(original)
        if monotonic() >= deadline:
            break
    return tuple(replayed)
