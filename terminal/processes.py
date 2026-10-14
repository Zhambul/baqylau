# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the processes that live below the program a terminal reports.

A terminal that names only the program it started hides the process that speaks
for a session. OpenCode2 is the case that needs this: its terminal program runs
the native server as a CHILD, and that child is the process that reports every
event. A window that reports only its own program therefore cannot answer the
one question ownership asks — does this window host the process of my session?

The whole table is read at once, because one read answers for every window and
costs the same as a read for one process. That read is slow on a busy machine,
so a terminal reports only its own programs, and only a reader that asks which
process a window hosts adds the processes below them with `with_descendants`.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import psutil

from terminal.models.values import WindowInfo, WindowProcess

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

PROCESS_FIELDS = ("pid", "ppid", "cmdline")


class ProcessTree:
    """Answer for the live children of a process from one read of the table."""

    def __init__(self, children: Mapping[int, Sequence[WindowProcess]]) -> None:
        """Keep the children of each process."""
        self._children = {parent_id: tuple(found) for parent_id, found in children.items()}

    @classmethod
    def sample(cls) -> ProcessTree:
        """Read every live process once.

        Returns:
            The tree of the processes that were alive at this moment.

        """
        children: dict[int, list[WindowProcess]] = {}
        for process in psutil.process_iter():
            with suppress(psutil.Error, OSError, SystemError):
                _record(children, process)
        return cls(children)

    def descendants(self, process_id: int | None) -> tuple[WindowProcess, ...]:
        """Return every live process below one process.

        Returns:
            The processes below the one asked for, at any depth.

        """
        if process_id is None:
            return ()
        return self._below(process_id, set())

    def hosted(self, reported: tuple[WindowProcess, ...]) -> tuple[WindowProcess, ...]:
        """Return the reported processes and every live process below them.

        Returns:
            The reported processes first, then each process below them once.

        """
        found = list(reported)
        known = {process.process_id for process in reported}
        for process in reported:
            for below in self.descendants(process.process_id):
                if below.process_id not in known:
                    known.add(below.process_id)
                    found.append(below)
        return tuple(found)

    def _below(self, process_id: int, seen: set[int]) -> tuple[WindowProcess, ...]:
        seen.add(process_id)
        found: list[WindowProcess] = []
        for child in self._children.get(process_id, ()):
            if child.process_id is None or child.process_id in seen:
                continue
            found.append(child)
            found.extend(self._below(child.process_id, seen))
        return tuple(found)


def with_descendants(windows: tuple[WindowInfo, ...]) -> tuple[WindowInfo, ...]:
    """Add the live processes below the processes that each window reports.

    Returns:
        The windows, each with its reported processes and every process below them.

    """
    if not any(window_info.processes for window_info in windows):
        return windows
    process_tree = ProcessTree.sample()
    return tuple(_hosting(window_info, process_tree) for window_info in windows)


def _hosting(window_info: WindowInfo, process_tree: ProcessTree) -> WindowInfo:
    return replace(window_info, processes=process_tree.hosted(window_info.processes))


def _record(children: dict[int, list[WindowProcess]], process: psutil.Process) -> None:
    described = process.as_dict(attrs=PROCESS_FIELDS)
    parent_id = int(described["ppid"] or 0)
    command = tuple(described["cmdline"] or ())
    found = WindowProcess(int(described["pid"]), command)
    children.setdefault(parent_id, []).append(found)
