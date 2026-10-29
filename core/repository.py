# Copyright (c) 2026 Zhambyl Yermagambet
"""Git repository and worktree facts about a directory on this machine."""

from __future__ import annotations

import shutil
import subprocess  # noqa: S404 -- Run a bounded local Git status query.
import time
from pathlib import Path
from typing import TYPE_CHECKING

from core.git_status import RepositoryStatus, parse_status

if TYPE_CHECKING:
    from collections.abc import Callable

GIT_TIMEOUT_SECONDS = 2
# Every query here only reads. Without this option `git status` can take the index lock to refresh the
# index; the time limit then kills it and leaves `.git/index.lock`, so the user's next Git command fails.
READ_ONLY = "--no-optional-locks"
GIT_EXECUTABLE = shutil.which("git") or "git"
# A session page and each wait of a test read the status of the same directory
# many times each second. Each read starts a Git process, which uses about 20 ms
# of CPU in a small repository and 50 ms in a large one. A read in this time
# after the last read of the directory, at the same session cursor, gives that
# status again. A change by the agent (a file, a command, the end of the turn)
# moves the cursor, so the first read after it reads Git again.
STATUS_REUSE_SECONDS = 1.0


class RepositoryQueries:
    """Resolve the stable project directory used to group sessions."""

    git_executable = GIT_EXECUTABLE

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start with no recent status."""
        self._clock = clock
        self._recent: dict[str, tuple[float, int, RepositoryStatus | None]] = {}

    def recent_status(self, working_directory: str, cursor: int) -> RepositoryStatus | None:
        """Return the Git status of a working directory, read at this session cursor at most `STATUS_REUSE_SECONDS` ago.

        Returns:
            The status of the last read in that time at the same cursor, or of a new read.

        """
        now = self._clock()
        recent = self._recent.get(working_directory)
        if recent is not None and _reusable(recent, now, cursor):
            return recent[2]
        found = self.status(working_directory)
        self._recent[working_directory] = (now, cursor, found)
        return found

    @classmethod
    def canonical_directory(cls, working_directory: str) -> str:
        """Return the resolved form of a working directory.

        Returns:
            Resolved form of a working directory.

        """
        if not working_directory:
            return ""
        return str(_canonical_path(working_directory))

    @classmethod
    def project_directory(cls, working_directory: str) -> str:
        """Return the main checkout directory for a working directory.

        Returns:
            Main checkout directory for a working directory.

        """
        if not working_directory:
            return ""
        canonical_path = _canonical_path(working_directory)
        git_marker = _find_git_marker(canonical_path)
        if git_marker is None or git_marker.is_dir():
            return str(canonical_path)
        project_path = _linked_project_path(git_marker)
        return str(canonical_path if project_path is None else project_path)

    @classmethod
    def run_git(cls, working_directory: str, *arguments: str) -> subprocess.CompletedProcess[str] | None:
        """Run one bounded Git query.

        Returns:
            The completed process.

        """
        try:
            return subprocess.run(  # noqa: S603 -- Use the configured Git executable with separate query arguments, without a shell.
                [cls.git_executable, READ_ONLY, "-C", working_directory, *arguments],
                capture_output=True,
                text=True,
                timeout=GIT_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None

    @classmethod
    def status(cls, working_directory: str) -> RepositoryStatus | None:
        """Return the current Git status for a working directory.

        Returns:
            Current Git status for a working directory.

        """
        if not working_directory:
            return None
        status_result = cls.run_git(
            working_directory,
            "status",
            "--porcelain=v2",
            "--branch",
        )
        if status_result is None or status_result.returncode != 0:
            return None
        branch, dirty = parse_status(status_result.stdout)
        working_path = _canonical_path(working_directory)
        worktree = working_path.name if (working_path / ".git").is_file() else None
        return RepositoryStatus(branch, worktree, dirty)


def _reusable(recent: tuple[float, int, RepositoryStatus | None], now: float, cursor: int) -> bool:
    read_at, read_cursor, _ = recent
    return read_cursor == cursor and 0 <= now - read_at < STATUS_REUSE_SECONDS


def _canonical_path(working_directory: str) -> Path:
    return Path(working_directory).resolve()


def _find_git_marker(working_path: Path) -> Path | None:
    if not working_path.is_dir():
        return None
    for candidate_directory in (working_path, *working_path.parents):
        git_marker = candidate_directory / ".git"
        if git_marker.exists():
            return git_marker
    return None


def _linked_project_path(git_marker: Path) -> Path | None:
    marker_text = git_marker.open(encoding="utf-8", errors="replace").readline().strip()
    if not marker_text.startswith("gitdir:"):
        return None
    git_path = Path(marker_text.removeprefix("gitdir:").strip())
    if not git_path.is_absolute():
        git_path = (git_marker.parent / git_path).resolve()
    if git_path.parent.name == "worktrees":
        return git_path.parent.parent.parent
    return None
