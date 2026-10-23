# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep independent native input subscriptions in one complete selection."""

from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path


class InputGroup(Enum):
    """Keep independent file producers from replacing each other's subscriptions."""

    CORE = auto()
    ADDITIONAL = auto()


@dataclass(frozen=True)
class InputPaths:
    """Keep additional inputs separate from core source and output updates."""

    source_directories: frozenset[Path] = frozenset()
    output_files: frozenset[Path] = frozenset()
    core_files: frozenset[Path] = frozenset()
    additional: frozenset[Path] = frozenset()

    def matches(self, path: Path, *, is_directory: bool) -> bool:
        """Select exact inputs, directory children, and new parents of missing inputs.

        A source file is selected by its exact path, so that the file shows
        again after its harness deletes and makes it again, for example a
        database write log.

        Returns:
            True only when the path can affect a selected input or output.

        """
        if path in self.output_files or path in self.core_files:
            return True
        return any(
            path == selected or path.is_relative_to(selected)
            or (is_directory and selected.is_relative_to(path))
            for selected in self.additional
        )

    def roots(self, profiles: tuple[Path, ...]) -> set[Path]:
        """Include parents so replacement and missing-file creation remain observable.

        Returns:
            Requested native watch roots before existing-parent selection.

        """
        return {
            *profiles, *self.source_directories,
            *(path.parent for path in self.output_files),
            *(_additional_root(path) for path in self.additional),
        }


class ResolvedPaths:
    """Resolve each path once while it stays selected.

    A resolve reads each folder of a path, and each source pass selects the
    same paths again. A harness does not change the links of its folders
    while its session runs, so a selected path keeps its first resolve. A
    path that leaves the selection is resolved again when it comes back.
    """

    def __init__(self) -> None:
        """Start with no resolved path."""
        self._resolved: dict[str, Path] = {}

    def resolve(self, paths: Iterable[str]) -> set[Path]:
        """Resolve the new paths, and forget the paths that are not selected now.

        Returns:
            The physical path of each selected path.

        """
        known = self._resolved
        self._resolved = {}
        for path in paths:
            resolved = known.get(path)
            if resolved is None:
                resolved = Path(path).resolve()
            self._resolved[path] = resolved
        return set(self._resolved.values())


class WatchRoots:
    """Resolve a requested folder once while it stays requested and is the same folder.

    Each source pass asks for the same watch roots again, and a resolve reads
    each folder of a path. In a replay of one agent session, the subscription step
    of a source pass took 0.53 ms of CPU, and 0.32 ms with the kept roots. A
    status read of the requested path and of its root tells that it is still
    the same folder, also through a link. A requested path that is not a
    folder is found again on each pass, so its root moves down when its
    folder comes.
    """

    def __init__(self) -> None:
        """Start with no found root."""
        self._resolved: dict[Path, Path] = {}

    def find(self, paths: Iterable[Path]) -> set[Path]:
        """Find the root of each requested path, and forget the paths that are not requested now.

        Returns:
            The nearest existing folder of each path, with its physical path resolved.

        """
        known = self._resolved
        self._resolved = {}
        return {self._root(known, path) for path in paths}

    def _root(self, known: Mapping[Path, Path], path: Path) -> Path:
        root = known.get(path)
        with suppress(OSError):
            if root is not None and path.samefile(root):
                self._resolved[path] = root
                return root
        if not path.is_dir():
            return existing_parent(path)
        root = path.resolve()
        self._resolved[path] = root
        return root


def existing_parent(path: Path) -> Path:
    """Find a native watch root even when the requested input does not exist yet.

    Returns:
        The nearest existing directory with its physical path resolved.

    """
    while not path.is_dir() and path != path.parent:
        path = path.parent
    return path.resolve()


def resolved_inputs(paths: frozenset[Path]) -> frozenset[Path]:
    """Keep lexical links and their physical targets in one watch selection.

    Returns:
        Both path forms, so target writes and link replacement remain observable.

    """
    return paths | frozenset(path.resolve() for path in paths)


def _additional_root(path: Path) -> Path:
    if path.is_dir() and not path.is_symlink():
        return path
    return path.parent
