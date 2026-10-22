# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the processes below a set of processes.

psutil finds the children of a process from the parent of each process on
the machine. On macOS, each parent read is one system call: with 2,200
processes, one read of the children took 30 ms to 70 ms of CPU. A liveness
check reads them about once each second, and a test daemon read them for each
session read. The macOS process library gives the children of one process
with one call of about 0.06 ms. Other systems read the parent of each process
one time for each read of the descendants.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes.util import find_library
from functools import partial
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping

# The first buffer holds this many process ids. A process with more children
# is read again with a larger buffer.
FIRST_CAPACITY = 256


def descendants(roots: Collection[int]) -> Mapping[int, tuple[int, ...]]:
    """Return the children of each root and of each process below the roots.

    Returns:
        The child process ids of each process that was read, at any depth.

    """
    children = _children_reader()
    found: dict[int, tuple[int, ...]] = {}
    pending = list(roots)
    while pending:
        process_id = pending.pop()
        if process_id not in found:
            found[process_id] = children(process_id)
            pending.extend(found[process_id])
    return found


def _children_reader() -> Callable[[int], tuple[int, ...]]:
    if _LIBRARY is not None:
        return partial(_listed_children, _LIBRARY)
    below: dict[int, list[int]] = {}
    for process in psutil.process_iter(["ppid"]):
        below.setdefault(process.info["ppid"], []).append(process.pid)
    return lambda process_id: tuple(below.get(process_id, ()))


def _listed_children(library: ctypes.CDLL, process_id: int) -> tuple[int, ...]:
    capacity = FIRST_CAPACITY
    while True:
        buffer = (ctypes.c_int * capacity)()
        count = library.proc_listchildpids(process_id, buffer, ctypes.sizeof(buffer))
        if count < capacity:
            return tuple(buffer[: max(count, 0)])
        capacity *= 2


def _library() -> ctypes.CDLL | None:
    if sys.platform != "darwin":
        return None
    library = ctypes.CDLL(find_library("proc"))
    library.proc_listchildpids.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_int)
    return library


_LIBRARY = _library()
