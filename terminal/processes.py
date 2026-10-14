# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the processes that live below the program a terminal reports.

A terminal that names only the program it started hides the process that speaks
for a session. OpenCode2 is the case that needs this: its terminal program runs
the native server as a CHILD, and that child is the process that reports every
event. A window that reports only its own program therefore cannot answer the
one question ownership asks — does this window host the process of my session?

The parent of each process comes from one table of the whole machine, because a
process can be at any depth below a window. That table keeps each parent
between reads (`terminal.process_parents`), and the command is read only for
the processes below a window. A terminal reports only its own programs, and
only a reader that asks which process a window hosts adds the processes below
them with `with_descendants`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import psutil

from terminal.models.values import WindowInfo, WindowProcess
from terminal.process_parents import ParentTable

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

_PARENTS = ParentTable()


class ProcessTree:
    """Answer for the live children of a process from one read of the table."""

    def __init__(self, children: Mapping[int, Sequence[WindowProcess]]) -> None:
        """Keep the children of each process."""
        self._children = {parent_id: tuple(found) for parent_id, found in children.items()}

    @classmethod
    def sample(cls, roots: Collection[int]) -> ProcessTree:
        """Read the live processes below the given processes.

        Returns:
            The tree of the processes that were alive below the roots at this moment.

        """
        below: dict[int, list[int]] = {}
        for process_id, parent_id in _PARENTS.parents().items():
            below.setdefault(parent_id, []).append(process_id)
        hosts = _subtree(below, roots) & below.keys()
        children = {host: _described(below[host]) for host in hosts}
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
    roots = {
        process.process_id
        for window_info in windows
        for process in window_info.processes
        if process.process_id is not None
    }
    if not roots:
        return windows
    process_tree = ProcessTree.sample(roots)
    return tuple(_hosting(window_info, process_tree) for window_info in windows)


def _hosting(window_info: WindowInfo, process_tree: ProcessTree) -> WindowInfo:
    return replace(window_info, processes=process_tree.hosted(window_info.processes))


def _subtree(
    below: Mapping[int, Sequence[int]], roots: Collection[int],
) -> set[int]:
    """Find the roots and every process below them.

    Returns:
        The process ids of the roots and their descendants.

    """
    found = set(roots)
    pending = list(roots)
    while pending:
        for process_id in below.get(pending.pop(), ()):
            if process_id not in found:
                found.add(process_id)
                pending.append(process_id)
    return found


def _described(process_ids: Sequence[int]) -> tuple[WindowProcess, ...]:
    """Read the command of each process; a process that cannot be read is left out.

    Returns:
        The readable processes with their commands.

    """
    found: list[WindowProcess] = []
    for process_id in process_ids:
        command = _command(process_id)
        if command is not None:
            found.append(WindowProcess(process_id, command))
    return tuple(found)


def _command(process_id: int) -> tuple[str, ...] | None:
    """Read the command of one process.

    Returns:
        The command, empty when it is protected, or None when the process cannot be read.

    """
    try:
        described = psutil.Process(process_id).as_dict(attrs=("cmdline",))
    except (psutil.Error, OSError, SystemError):
        return None
    return tuple(described["cmdline"] or ())
