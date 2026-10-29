# Copyright (c) 2026 Zhambyl Yermagambet
"""A session data read uses the Git status of the last second again, while the session does not change.

Each read of a session, by a session page or by each poll of a test wait,
started a `git status` process in the working directory of the session. An e2e
run read it about 7,000 times, and each read used about 4 ms of CPU in the
application and 16 to 45 ms in Git.

A reuse by time alone gave a clean status after the agent changed a file: the
wait for the end of the turn read the status before the change, and the read
after the turn came in the same second (e2e: "a session reports exact
repository state before and after a change").
"""

from __future__ import annotations

import subprocess  # noqa: S404 -- Run real Git in a private repository.
from functools import partial
from typing import TYPE_CHECKING

from core.repository import STATUS_REUSE_SECONDS, RepositoryQueries

if TYPE_CHECKING:
    from pathlib import Path

HALF_TIME = STATUS_REUSE_SECONDS / 2
CURSOR = 7


def _repository(tmp_path: Path) -> str:
    subprocess.run(  # noqa: S603 -- Fixed arguments in a private repository.
        (RepositoryQueries.git_executable, "-C", str(tmp_path), "init", "-q"), check=True, capture_output=True,
    )
    return str(tmp_path)


def test_a_read_soon_after_gives_the_last_status(tmp_path: Path) -> None:
    """A change after a read shows only in a read after the reuse time."""
    directory = _repository(tmp_path)
    queries = RepositoryQueries(clock=partial(next, iter((0, HALF_TIME, STATUS_REUSE_SECONDS))))

    first = queries.recent_status(directory, CURSOR)
    (tmp_path / "new.txt").write_text("new\n", encoding="utf-8")
    again = queries.recent_status(directory, CURSOR)
    later = queries.recent_status(directory, CURSOR)

    assert first is not None
    assert again is first
    assert later is not None
    assert (first.dirty, later.dirty) == (False, True)


def test_a_session_change_reads_the_status_again(tmp_path: Path) -> None:
    """A read at a newer session cursor shows the change at once."""
    directory = _repository(tmp_path)
    queries = RepositoryQueries(clock=partial(next, iter((0, HALF_TIME))))

    before = queries.recent_status(directory, CURSOR)
    (tmp_path / "new.txt").write_text("new\n", encoding="utf-8")
    after = queries.recent_status(directory, CURSOR + 1)

    assert before is not None
    assert after is not None
    assert (before.dirty, after.dirty) == (False, True)
