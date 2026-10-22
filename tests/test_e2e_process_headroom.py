# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the stop of a live E2E run that would use up the processes of the user."""

from __future__ import annotations

import os
import resource
from types import SimpleNamespace
from typing import TYPE_CHECKING

import psutil

from tests.e2e import e2e_process_headroom

if TYPE_CHECKING:
    import pytest

LIMIT = 300
ZOMBIES = 120
LIVE = 80
USER = SimpleNamespace(real=os.getuid())


def test_enough_free_processes_start_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the run when the workers have room."""
    _install(monkeypatch, zombies=0)

    assert e2e_process_headroom.headroom_problem(1) is None


def test_zombies_of_one_parent_stop_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Name the parent that keeps the ended processes, so that the user can restart it."""
    _install(monkeypatch, zombies=ZOMBIES)

    problem = e2e_process_headroom.headroom_problem(2)

    assert problem is not None
    assert f"(pid {os.getpid()}) keeps {ZOMBIES}" in problem
    free = LIMIT - ZOMBIES - LIVE
    assert f"only {free} of {LIMIT}" in problem


def _install(monkeypatch: pytest.MonkeyPatch, *, zombies: int) -> None:
    live = [_process(USER, psutil.STATUS_RUNNING) for _ in range(LIVE)]
    ended = [_process(USER, psutil.STATUS_ZOMBIE) for _ in range(zombies)]
    other_user = _process(SimpleNamespace(real=os.getuid() + 1), psutil.STATUS_ZOMBIE)
    processes = (*live, *ended, other_user)
    monkeypatch.setattr(resource, "getrlimit", lambda _kind: (LIMIT, LIMIT))
    monkeypatch.setattr(psutil, "process_iter", lambda _attrs: iter(processes))


def _process(user: SimpleNamespace, status: str) -> SimpleNamespace:
    return SimpleNamespace(info={"uids": user, "status": status, "ppid": os.getpid()})
