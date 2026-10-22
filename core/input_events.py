# Copyright (c) 2026 Zhambyl Yermagambet
"""Receive native input changes without scanning on a timer."""

import sys
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from watchdog.events import FileSystemEvent, FileSystemEventHandler

from core.input_paths import InputGroup, InputPaths, existing_parent
from core.kernel_events import KernelEvents

if sys.platform == "darwin":
    # The watchdog FSEvents observer keeps memory for each change (see the module).
    from core.fsevents_observer import observer as native_observer
else:
    from watchdog.observers import Observer

    native_observer = Observer

if TYPE_CHECKING:
    from watchdog.observers.api import ObservedWatch


class InputEvents(FileSystemEventHandler):
    """Watch input directories, open files, and harness processes."""

    def __init__(
        self,
        changed: Callable[[], None],
        profiles: tuple[Path, ...],
        exited: Callable[[], None] | None = None,
    ) -> None:
        """Set up directory discovery and direct file-write notices.

        A process exit calls `exited`, or `changed` when there is no `exited`.
        """
        self._changed = changed
        self._profiles = profiles
        self._observer = native_observer()
        self._watches: dict[Path, ObservedWatch] = {}
        self._paths = InputPaths()
        self._lock = Lock()
        self._kernel = KernelEvents(changed, exited)

    def start(self) -> None:
        """Start the native observer before the initial input read."""
        self._observer.start()
        self._kernel.start()

    def watch_files(self, paths: set[Path], *, input_group: InputGroup = InputGroup.CORE) -> None:
        """Register direct writes before the next read, including replacement files.

        The directory watches change only when the additional inputs change.
        Each source pass asks for the same inputs again, and the core update
        of that pass already found the watch roots.
        """
        selected = frozenset(paths)
        with self._lock:
            new_additional = input_group is InputGroup.ADDITIONAL and selected != self._paths.additional
            if input_group is InputGroup.CORE:
                self._paths = replace(self._paths, core_files=selected)
            else:
                self._paths = replace(self._paths, additional=selected)
        if new_additional:
            self.update(set(self._paths.source_directories), set(self._paths.output_files))
        if self._kernel.update_files(set(self._paths.core_files | self._paths.additional)):
            self._changed()

    def watch_processes(self, process_ids: set[int]) -> None:
        """Receive harness process exit notices through the same native wait."""
        self._kernel.update(process_ids)

    def update(self, source_directories: set[Path], output_files: set[Path]) -> None:
        """Watch current inputs, including the parents of missing files."""
        with self._lock:
            self._paths = replace(
                self._paths, source_directories=frozenset(source_directories), output_files=frozenset(output_files),
            )
        roots = self._paths.roots(self._profiles)
        roots = {existing_parent(root) for root in roots}
        # A missing input at the top of the file system must not watch the whole disk.
        roots = {root for root in roots if root != root.parent}
        roots = {
            root for root in roots
            if not any(parent in roots for parent in root.parents)
        }
        for root in self._watches.keys() - roots:
            self._observer.unschedule(self._watches.pop(root))
        for root in roots - self._watches.keys():
            self._watches[root] = self._observer.schedule(
                self, str(root), recursive=True,
            )

    def on_any_event(self, event: FileSystemEvent) -> None:
        """Signal only input writes, moves, and deletions.

        On macOS the kernel queue also watches each open input file, and it
        sends its notice before the directory observer. So a write to that
        file sent two notices, and the second one started one more source
        pass that found nothing new: about one empty pass for each line that
        an agent wrote. A write to a file that the kernel queue watches now
        sends only the kernel notice. A new, moved or deleted file still
        sends the observer notice.
        """
        if event.event_type not in {"created", "modified", "moved", "deleted"}:
            return
        paths = (
            Path(str(event.src_path)),
            Path(str(event.dest_path)),
        )
        if _kernel_sees(event, self._kernel.watched_inodes):
            return
        with self._lock:
            relevant = any(
                self._paths.matches(path, is_directory=event.is_directory) or _is_harness_input(path)
                for path in paths
            )
        if relevant:
            self._changed()

    def close(self) -> None:
        """Stop and join the observer."""
        self._observer.stop()
        self._observer.join()
        self._kernel.close()


def _kernel_sees(event: FileSystemEvent, watched_inodes: Mapping[Path, int]) -> bool:
    """Tell if the kernel queue also sent a notice of this change.

    It is so only for a change of a file whose descriptor the queue watches
    and that is still the file at the path, not a file that a rename or a new
    file replaced.

    Returns:
        True when the kernel queue sees this change.

    """
    if event.event_type != "modified" or event.is_directory:
        return False
    path = Path(str(event.src_path))
    inode = watched_inodes.get(path)
    if inode is None:
        return False
    try:
        return path.stat().st_ino == inode
    except OSError:
        return False


def _is_harness_input(path: Path) -> bool:
    # A new session starts in a new record file or task file. A database is an
    # input only when a source names it, so the other databases of a harness,
    # for example its logs, do not wake the engine.
    return path.suffix == ".jsonl" or (
        path.suffix == ".json"
        and any(part in {"tasks", "teams"} for part in path.parts)
    )
