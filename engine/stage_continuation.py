# Copyright (c) 2026 Zhambyl Yermagambet
"""Let each bounded engine stage start its own next pass."""

from core.work_queue import WorkKind, WorkQueue

CONTINUATION_SECONDS = 0.01


def continue_stage(work_queue: WorkQueue, work_kind: WorkKind, key: str, *, worked: bool) -> None:
    """Wake the stage again soon after a pass that did work, and clear the wake after a pass that did none.

    A bounded stage reads at most one page in a pass, and it cannot know that
    this page was the last one. So it asks for one more pass, and the first
    pass that finds no work ends the chain. A new fact must never be the only
    thing that starts the next page.
    """
    work_queue.set_deadline(work_kind, CONTINUATION_SECONDS if worked else None, key)
