# Copyright (c) 2026 Zhambyl Yermagambet
"""Stop a live E2E run that would use up the processes of the user.

The system limits the processes of one user (`kern.maxprocperuid` on macOS,
2,666 on the test machine). Each live worker runs a daemon, a harness CLI and
its tools. A process that ended stays as a zombie until its parent waits for
it, and a zombie also counts. Kitty before 0.49.0 on macOS stops waiting for
the programs of its closed windows after a window that used the graphics
protocol closes (kitty issue 10436). One such Kitty kept 2,180 zombies after
eight days of journeys, and a run with eight workers then made each new
process of the user fail, also outside the tests. So the run stops before it
starts, and it names that parent.
"""

from __future__ import annotations

import os
import resource
from collections import Counter
from itertools import starmap
from typing import TYPE_CHECKING

import psutil
import pytest

if TYPE_CHECKING:
    from collections.abc import Iterable

# The processes that one worker can run at one time, and a reserve for the user.
WORKER_PROCESSES = 40
USER_RESERVE = 100


def pytest_sessionstart(session: pytest.Session) -> None:
    """Stop the run when the user has too few free processes for its workers."""
    if hasattr(session.config, "workerinput"):
        return
    message = headroom_problem(_workers(session.config))
    if message is not None:
        pytest.exit(message, returncode=pytest.ExitCode.USAGE_ERROR)


def headroom_problem(workers: int) -> str | None:
    """Tell why the user has too few free processes for the workers.

    Returns:
        The problem, or None when enough processes are free.

    """
    limit, _hard_limit = resource.getrlimit(resource.RLIMIT_NPROC)
    user_processes = tuple(_user_processes(os.getuid()))
    free = limit - len(user_processes)
    needed = workers * WORKER_PROCESSES + USER_RESERVE
    if free >= needed:
        return None
    return (
        f"only {free} of {limit} processes of this user are free, and {workers} workers need about {needed}. "
        f"Ended processes that their parent did not wait for: {_zombie_parents(user_processes)}. "
        "Restart that parent, or use fewer workers."
    )


def _workers(config: pytest.Config) -> int:
    workers = getattr(config.option, "numprocesses", None)
    return workers if isinstance(workers, int) and workers > 0 else 1


def _user_processes(user_id: int) -> Iterable[psutil.Process]:
    for process in psutil.process_iter(["uids", "status", "ppid"]):
        user_ids = process.info["uids"]
        if user_ids is not None and user_ids.real == user_id:
            yield process


def _zombie_parents(user_processes: Iterable[psutil.Process]) -> str:
    zombies = Counter(process.info["ppid"] for process in user_processes if _ended(process))
    return "; ".join(starmap(_holder, zombies.most_common(3))) or "none"


def _ended(process: psutil.Process) -> bool:
    status: str = process.info["status"]
    return status == psutil.STATUS_ZOMBIE


def _holder(process_id: int, count: int) -> str:
    try:
        name = psutil.Process(process_id).name()
    except psutil.Error:
        name = "a process that ended"
    return f"{name} (pid {process_id}) keeps {count}"
