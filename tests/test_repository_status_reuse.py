# Copyright (c) 2026 Zhambyl Yermagambet
"""A session data read uses the Git status of the last second again.

Each read of a session, by a session page or by each poll of a test wait,
started a `git status` process in the working directory of the session. An e2e
run read it about 7,000 times, and each read used about 4 ms of CPU in the
application and 16 to 45 ms in Git.
"""

from __future__ import annotations

import subprocess  # noqa: S404 -- Run real Git in a private repository.
from functools import partial
from typing import TYPE_CHECKING

from core.repository import STATUS_REUSE_SECONDS, RepositoryQueries

if TYPE_CHECKING:
    from pathlib import Path

HALF_TIME = STATUS_REUSE_SECONDS / 2


def test_a_read_soon_after_gives_the_last_status(tmp_path: Path) -> None:
    """A change after a read shows only in a read after the reuse time."""
    subprocess.run(  # noqa: S603 -- Fixed arguments in a private repository.
        (RepositoryQueries.git_executable, "-C", str(tmp_path), "init", "-q"), check=True, capture_output=True,
    )
    queries = RepositoryQueries(clock=partial(next, iter((0, HALF_TIME, STATUS_REUSE_SECONDS))))
    directory = str(tmp_path)

    first = queries.recent_status(directory)
    (tmp_path / "new.txt").write_text("new\n", encoding="utf-8")
    again = queries.recent_status(directory)
    later = queries.recent_status(directory)

    assert first is not None
    assert again is first
    assert later is not None
    assert (first.dirty, later.dirty) == (False, True)
