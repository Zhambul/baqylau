# Copyright (c) 2026 Zhambyl Yermagambet
"""Combine work notices and wait for data or a known deadline."""

from collections.abc import MutableMapping
from enum import Enum, auto
from math import isfinite
from threading import Condition
from time import monotonic


class WorkKind(Enum):
    """Name the stages that can have pending work."""

    EXTENSIONS = auto()
    # A watched harness process exited: sample the terminal windows again.
    PROCESSES = auto()
    SOURCES = auto()
    EXTENSION_SOURCES = auto()
    RAW = auto()
    CANONICAL = auto()
    # Remove old debug data. It is the last stage, so new input goes first.
    RETENTION = auto()


class WorkQueue:
    """Keep notices until the worker takes them, including notices during work."""

    def __init__(self) -> None:
        """Create an empty queue with no timed wake."""
        self._condition = Condition()
        self._pending: set[WorkKind] = set()
        self._deadlines: dict[tuple[WorkKind, str], float] = {}
        self._closed = False

    def put(self, work_kind: WorkKind) -> None:
        """Make one stage ready."""
        with self._condition:
            self._pending.add(work_kind)
            self._condition.notify()

    def take_notice(self, work_kind: WorkKind) -> bool:
        """Remove the notice of a stage that starts to read its input now.

        A deadline of the stage stays. A writer puts its notice after its
        commit, so a commit before this call is in the input that the stage
        reads, and a commit after it puts the notice again.

        Returns:
            True when the stage had a notice.

        """
        with self._condition:
            noticed = work_kind in self._pending
            self._pending.discard(work_kind)
            return noticed

    def schedule(self, work_kind: WorkKind, delay: float, key: str = "") -> None:
        """Wake a stage at its earliest known deadline."""
        with self._condition:
            deadline = monotonic() + max(0, delay)
            identity = work_kind, key
            self._deadlines[identity] = min(self._deadlines.get(identity, deadline), deadline)
            self._condition.notify()

    def take(self) -> set[WorkKind]:
        """Wait for work.

        Returns:
            Ready stages, or an empty set after close.

        """
        with self._condition:
            while not self._closed:
                now = monotonic()
                self._pending.update(_passed(self._deadlines, now))
                if self._pending:
                    pending = self._pending
                    self._pending = set()
                    return pending
                timeout = min(self._deadlines.values()) - now if self._deadlines else None
                self._condition.wait(timeout)
            return set()

    def set_deadline(self, work_kind: WorkKind, delay: float | None, key: str) -> None:
        """Replace or clear one owned deadline without changing other producers.

        Raises:
            ValueError: If a supplied delay is not finite.

        """
        if delay is not None and not isfinite(delay):
            message = "work deadline delay must be finite"
            raise ValueError(message)
        with self._condition:
            identity = work_kind, key
            if delay is None:
                self._deadlines.pop(identity, None)
            else:
                self._deadlines[identity] = monotonic() + max(0, delay)
            self._condition.notify()

    def close(self) -> None:
        """Release a waiting worker at shutdown."""
        with self._condition:
            self._closed = True
            self._condition.notify_all()


def _passed(
    deadlines: MutableMapping[tuple[WorkKind, str], float],
    now: float,
) -> set[WorkKind]:
    """Remove the deadlines that passed.

    Returns:
        The stages of those deadlines.

    """
    passed = {identity for identity, deadline in deadlines.items() if deadline <= now}
    for identity in passed:
        deadlines.pop(identity)
    return {work_kind for work_kind, _key in passed}
