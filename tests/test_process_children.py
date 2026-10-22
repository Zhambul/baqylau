# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the read of the processes below a process on a real process tree."""

from __future__ import annotations

import os
import sys
import time
from functools import partialmethod
from typing import TYPE_CHECKING

import psutil
import pytest

from core import process_children
from terminal import processes

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SHELL = "/bin/sh"
FAMILY = "sleep 30 & sleep 30 & wait"
CHILD_COUNT = 2
TIMEOUT_SECONDS = 5.0
POLL_SECONDS = 0.02


@pytest.fixture
def family() -> Iterator[psutil.Process]:
    """Start a shell with two children, and stop the three processes after the test.

    Yields:
        The shell, after both children started.

    Raises:
        AssertionError: If the children do not start in time.

    """
    shell = psutil.Popen((SHELL, "-c", FAMILY))
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while len(shell.children()) < CHILD_COUNT:
        if time.monotonic() > deadline:
            msg = "the shell did not start its children"
            raise AssertionError(msg)
        time.sleep(POLL_SECONDS)
    children = shell.children()
    yield shell
    for process in (*children, shell):
        process.kill()
    psutil.wait_procs((*children, shell), timeout=TIMEOUT_SECONDS)


def test_descendants_read_every_depth(family: psutil.Process) -> None:
    """Read the children of a process and of each process below it."""
    below = process_children.descendants((os.getpid(),))
    children = {child.pid for child in family.children()}

    assert family.pid in below[os.getpid()]
    assert set(below[family.pid]) == children


def test_descendants_without_process_library(family: psutil.Process, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the same tree from the table of parents on a system with no process library."""
    expected = set(process_children.descendants((family.pid,))[family.pid])
    monkeypatch.setattr(process_children, "_LIBRARY", None)

    assert set(process_children.descendants((family.pid,))[family.pid]) == expected


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires the macOS process library")
def test_full_buffer_reads_again(family: psutil.Process, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read again with a larger buffer when the children fill the first one."""
    monkeypatch.setattr(process_children, "FIRST_CAPACITY", 1)

    assert len(process_children.descendants((family.pid,))[family.pid]) == CHILD_COUNT


def test_tree_reads_commands_below_window(family: psutil.Process) -> None:
    """Describe the processes below a window program with their commands."""
    below = processes.ProcessTree.sample((family.pid,)).descendants(family.pid)
    commands = sorted(process.command for process in below)

    assert commands == [("sleep", "30"), ("sleep", "30")]


def test_tree_leaves_out_unreadable_process(family: psutil.Process, monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave out a process whose command cannot be read and keep the others."""
    protected, readable = family.children()
    guarded = partialmethod(_guarded_command, psutil.Process.as_dict, protected.pid)
    monkeypatch.setattr(psutil.Process, "as_dict", guarded)

    below = processes.ProcessTree.sample((family.pid,)).descendants(family.pid)

    assert [process.process_id for process in below] == [readable.pid]


def _guarded_command(
    process: psutil.Process,
    read_command: Callable[..., dict[str, object]],
    protected_id: int,
    attrs: tuple[str, ...],
) -> dict[str, object]:
    if process.pid == protected_id:
        message = "protected process"
        raise SystemError(message)
    return read_command(process, attrs=attrs)
