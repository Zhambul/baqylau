# Copyright (c) 2026 Zhambyl Yermagambet
"""Watch macOS directories with FSEvents, and keep no memory for each change.

The FSEvents callback of watchdog 6.0.0 (`src/watchdog_fsevents.c`) has two
leaks. It does not release the four lists that it gives to Python, and a
`NativeEvent` does not free its memory. So each change of a file in a watched
directory kept about 400 bytes until the daemon stopped: with the live mix of
agent sessions, about 12 MB in each hour. The watchdog source after 6.0.0
corrects both leaks, but no release has the correction yet.

For watchdog 6.0.0 only, this observer makes each native change a Python
object, and it releases the reference that the C callback keeps on each list.
Remove this module when a watchdog release has the correction.
"""

from __future__ import annotations

import ctypes
import logging
from dataclasses import dataclass
from itertools import starmap
from typing import ClassVar

from watchdog import version
from watchdog.observers.api import BaseObserver
from watchdog.observers.fsevents import FSEventsEmitter, FSEventsObserver

LEAKING_WATCHDOG_VERSION = "6.0.0"
# The FSEvents flags that the watchdog emitter reads (CoreServices FSEvents.h).
ROOT_CHANGED_FLAG = 0x20
CREATED_FLAG = 0x100
REMOVED_FLAG = 0x200
INODE_META_FLAG = 0x400
RENAMED_FLAG = 0x800
MODIFIED_FLAG = 0x1000
OWNER_FLAG = 0x4000
XATTR_FLAG = 0x8000
DIRECTORY_FLAG = 0x20000

# The C callback gives four lists: the paths, inodes, flags and ids of the changes.
# Watchdog declares the paths as bytes, and its C code gives str.
type NativePaths = list[bytes]
type NativeNumbers = list[int]

_logger = logging.getLogger(__name__)
_release_reference = ctypes.pythonapi.Py_DecRef
_release_reference.argtypes = (ctypes.py_object,)
_release_reference.restype = None


class _Flag:
    """Read one flag of a native change as a bool."""

    def __init__(self, mask: int) -> None:
        self.mask = mask

    def __get__(self, native_change: NativeChange, owner: type[NativeChange] | None = None) -> bool:
        return bool(native_change.flags & self.mask)


@dataclass(frozen=True, slots=True)
class NativeChange:
    """One native FSEvents change, with the values that the watchdog emitter reads."""

    path: str | bytes
    inode: int | None
    flags: int

    is_root_changed: ClassVar[_Flag] = _Flag(ROOT_CHANGED_FLAG)
    is_created: ClassVar[_Flag] = _Flag(CREATED_FLAG)
    is_removed: ClassVar[_Flag] = _Flag(REMOVED_FLAG)
    is_inode_meta_mod: ClassVar[_Flag] = _Flag(INODE_META_FLAG)
    is_renamed: ClassVar[_Flag] = _Flag(RENAMED_FLAG)
    is_modified: ClassVar[_Flag] = _Flag(MODIFIED_FLAG)
    is_owner_change: ClassVar[_Flag] = _Flag(OWNER_FLAG)
    is_xattr_mod: ClassVar[_Flag] = _Flag(XATTR_FLAG)
    is_directory: ClassVar[_Flag] = _Flag(DIRECTORY_FLAG)


class LeakFreeEmitter(FSEventsEmitter):
    """Give the watchdog emitter Python changes, and release the lists of the C callback."""

    def events_callback(
        self,
        paths: NativePaths,
        inodes: NativeNumbers,
        flags: NativeNumbers,
        ids: NativeNumbers,
    ) -> None:
        """Queue the changes of one native callback, as the watchdog emitter does."""
        try:
            self._queue_changes(_changes(paths, inodes, flags))
        except Exception:
            # As in watchdog: an error must not stop the native run loop.
            _logger.exception("Unhandled exception in fsevents callback")
        finally:
            # The C callback keeps one reference on each list and never releases it.
            for native_list in (paths, inodes, flags, ids):
                _release_reference(native_list)

    def _queue_changes(self, changes: list[NativeChange]) -> None:
        with self._lock:
            self.queue_events(self.timeout, changes)


class LeakFreeObserver(FSEventsObserver):
    """The watchdog FSEvents observer with an emitter that keeps no memory for each change."""

    def __init__(self) -> None:
        """Use the leak-free emitter; the rest is the watchdog FSEvents observer."""
        BaseObserver.__init__(self, LeakFreeEmitter)


def _changes(paths: NativePaths, inodes: NativeNumbers, flags: NativeNumbers) -> list[NativeChange]:
    return list(starmap(NativeChange, zip(paths, inodes, flags, strict=True)))


def observer() -> BaseObserver:
    """Return an FSEvents observer that keeps no memory for each change.

    Returns:
        The leak-free observer for watchdog 6.0.0, else the watchdog observer.

    """
    if version.VERSION_STRING == LEAKING_WATCHDOG_VERSION:
        return LeakFreeObserver()
    return FSEventsObserver()
