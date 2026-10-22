# Copyright (c) 2026 Zhambyl Yermagambet
"""Remember the processes below a PTY window while they are linked to it.

A harness can start a tool in a new session of its own. When the tool's
parent exits, the tool moves to the system process, and the window cannot
find it from its own process any more. So each read keeps the identity of
each process that it found, and a close also stops a kept process that still
runs.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import psutil

from core import process_children

if TYPE_CHECKING:
    import threading

    from terminal.impl.pty.runtime import ObservedProcess


def observe_descendants(
    root_pid: int,
    identities: dict[int, float],
    lock: threading.Condition,
) -> tuple[ObservedProcess, ...]:
    """Store descendants while they still have a link to the root process.

    Returns:
        The descendants that the process has now.

    """
    found = live_descendants(root_pid)
    found_identities: dict[int, float] = {}
    for process in found:
        with contextlib.suppress(psutil.Error, OSError, SystemError):
            found_identities[process.pid] = process.create_time()
    with lock:
        identities.update(found_identities)
    return found


def live_descendants(root_pid: int) -> tuple[ObservedProcess, ...]:
    """Return the live processes below one process, at any depth.

    Returns:
        The processes below the root that are still live.

    """
    found: list[ObservedProcess] = []
    for children in process_children.descendants((root_pid,)).values():
        for child_id in children:
            with contextlib.suppress(psutil.Error, OSError, SystemError):
                found.append(psutil.Process(child_id))
    return tuple(found)


def owned_descendants(
    root_pid: int,
    identities: dict[int, float],
    lock: threading.Condition,
) -> tuple[ObservedProcess, ...]:
    """Return stored descendants that are still live.

    Returns:
        The live descendants.

    """
    observed = {child.pid: child for child in observe_descendants(root_pid, identities, lock)}
    with lock:
        stored_identities = tuple(identities.items())
    for pid, created_at in stored_identities:
        if pid not in observed:
            candidate = _matching_process(pid, created_at)
            if candidate is not None:
                observed[pid] = candidate
    return tuple(observed.values())


def _matching_process(pid: int, created_at: float) -> ObservedProcess | None:
    try:
        candidate = psutil.Process(pid)
    except (psutil.Error, OSError, SystemError):
        return None
    try:
        has_matching_identity = candidate.create_time() == created_at
    except (psutil.Error, OSError, SystemError):
        return None
    return candidate if has_matching_identity else None
