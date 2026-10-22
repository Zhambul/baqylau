# Copyright (c) 2026 Zhambyl Yermagambet
"""Wait for process exit and open file writes with native notifications."""

import contextlib
import os
import select
import selectors
import socket
import stat
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from threading import Event, Thread
from types import MappingProxyType

from core.process_subscriptions import NativeQueue, ProcessSubscriptions


class KernelEvents:
    """Use kqueue on macOS and process descriptors on Linux."""

    def __init__(
        self,
        changed: Callable[[], None],
        exited: Callable[[], None] | None = None,
    ) -> None:
        """Set up the blocking wait and its stop signal.

        A process exit calls `exited`, or `changed` when there is no `exited`.
        """
        self._changed = changed
        self._exited = exited or changed
        reader, writer = socket.socketpair()
        self._reader = reader
        self._writer = writer
        self._selector = selectors.DefaultSelector()
        self._selector.register(self._reader, selectors.EVENT_READ)
        if sys.platform == "darwin":
            self._queue = select.kqueue()
            self._selector.register(self._queue, selectors.EVENT_READ)
        else:
            self._queue = None
        self._processes = ProcessSubscriptions(self._selector, self._queue, self._exited)
        self._files: dict[Path, tuple[int, int]] = {}
        # The inode of each watched file: a write to the file that is at the
        # path now sends a kernel notice. The observer thread reads it.
        self.watched_inodes: Mapping[Path, int] = MappingProxyType({})
        self._stopping = Event()
        self._thread = Thread(target=self._run, name="baqylau-process-events", daemon=True)

    def start(self) -> None:
        """Start the blocking kernel wait."""
        self._thread.start()

    def update(self, process_ids: set[int]) -> None:
        """Replace process subscriptions without a gap in exit detection."""
        self._processes.update(process_ids)

    def update_files(self, paths: set[Path]) -> bool:
        """Watch open files on macOS; Linux uses the directory observer.

        Returns:
            True if a file watch was added.

        """
        added = False
        for path in self._files.keys() - paths:
            os.close(self._files.pop(path)[0])
        for path in paths:
            with contextlib.suppress(FileNotFoundError):
                added = self._watch_file(path) or added
        inodes = {watched: watch[1] for watched, watch in self._files.items()}
        self.watched_inodes = MappingProxyType(inodes)
        return added

    def close(self) -> None:
        """Wake the kernel wait and release descriptors."""
        self._stopping.set()
        self._writer.send(b"x")
        self._thread.join()
        self._processes.close()
        for descriptor, _inode in self._files.values():
            os.close(descriptor)
        self._selector.close()
        if sys.platform == "darwin":
            self._queue.close()
        for connection in (self._reader, self._writer):
            connection.close()

    def _run(self) -> None:
        while not self._stopping.is_set():
            for key, _mask in self._selector.select():
                if key.fileobj is self._reader:
                    return
                capacity = len(self._processes.process_ids) + len(self._files)
                if _process_exited(self._selector, self._queue, key, capacity):
                    self._exited()
                else:
                    self._changed()

    def _watch_file(self, path: Path) -> bool:
        if sys.platform != "darwin":
            return False
        inode = _watchable_inode(path)
        previous = self._files.get(path)
        if inode is None or (previous is not None and previous[1] == inode):
            return False
        if previous is not None:
            os.close(self._files.pop(path)[0])
        descriptor = os.open(path, os.O_RDONLY)
        # A truncate sends only NOTE_ATTRIB. The directory observer sends no
        # notice of a change to a watched file (`InputEvents`), so this queue
        # must see each change that the observer sees.
        event = select.kevent(
            descriptor,
            filter=select.KQ_FILTER_VNODE,
            flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
            fflags=(
                select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND | select.KQ_NOTE_ATTRIB
                | select.KQ_NOTE_DELETE | select.KQ_NOTE_RENAME
            ),
        )
        try:
            self._queue.control([event], 0)
        except OSError:
            os.close(descriptor)
            raise
        self._files[path] = (descriptor, os.fstat(descriptor).st_ino)
        return True


def _process_exited(
    selector: selectors.BaseSelector,
    queue: NativeQueue | None,
    key: selectors.SelectorKey,
    capacity: int,
) -> bool:
    """Read one kernel notice, and tell a process exit from a file write.

    Returns:
        True for a process exit.

    """
    if queue is None:
        # On Linux the selector holds only process descriptors.
        selector.unregister(key.fileobj)
        return True
    events = queue.control(None, max(1, capacity), 0)
    return any(event.filter == select.KQ_FILTER_PROC for event in events)


def _watchable_inode(path: Path) -> int | None:
    """Return the inode of a regular file or a directory, or None for another file type.

    An open of a named pipe waits for a writer, and an agent can send a
    command output to one.

    Returns:
        The inode, or None.

    """
    status = path.stat()
    watchable = stat.S_ISREG(status.st_mode) or stat.S_ISDIR(status.st_mode)
    return status.st_ino if watchable else None
