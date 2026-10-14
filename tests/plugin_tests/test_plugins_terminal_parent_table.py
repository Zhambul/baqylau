# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the processes below a window from a parent table that lives between reads.

A read of the parent and the command of each of 2,500 processes took 190 ms to
290 ms of the engine thread, about once each second.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from terminal import process_parents, processes
from terminal.models.values import WindowProcess
from tests.plugin_tests.support_process_table import SYSTEM_PROCESS_ID, FakeProcesses

if TYPE_CHECKING:
    import pytest

ROOT = 1
CHILD = 2
GRANDCHILD = 3
OTHER = 4
PROTECTED = 5
KITTY = ("kitty",)
CHILD_COMMAND = ("child",)
GRANDCHILD_COMMAND = ("grandchild",)
READS_AFTER_PAUSE = 2


def test_sample_skips_unreadable_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip one protected process and keep the readable process tree."""
    FakeProcesses({
        ROOT: (SYSTEM_PROCESS_ID, KITTY), CHILD: (ROOT, CHILD_COMMAND), PROTECTED: (ROOT, None),
    }).install(monkeypatch)

    sampled = processes.ProcessTree.sample((ROOT,))

    assert sampled.descendants(ROOT) == (WindowProcess(CHILD, CHILD_COMMAND),)


def test_sample_reads_only_new_parents(monkeypatch: pytest.MonkeyPatch) -> None:
    """A later sample reads only the parent of a new process, and no command outside the windows."""
    fake = FakeProcesses({
        ROOT: (SYSTEM_PROCESS_ID, KITTY), CHILD: (ROOT, CHILD_COMMAND), OTHER: (SYSTEM_PROCESS_ID, KITTY),
    })
    fake.install(monkeypatch)
    processes.ProcessTree.sample((ROOT,))
    fake.table[GRANDCHILD] = (CHILD, GRANDCHILD_COMMAND)

    below = processes.ProcessTree.sample((ROOT,)).descendants(ROOT)

    assert [process.process_id for process in below] == [CHILD, GRANDCHILD]
    assert set(fake.parent_reads.values()) == {1}
    assert OTHER not in fake.command_reads


def test_parent_is_read_again_when_gone_or_old(monkeypatch: pytest.MonkeyPatch) -> None:
    """A child of an exited process moves to the system process; after a pause, a process id can be new."""
    fake = FakeProcesses({ROOT: (SYSTEM_PROCESS_ID, KITTY), CHILD: (ROOT, CHILD_COMMAND)})
    fake.table[GRANDCHILD] = (CHILD, GRANDCHILD_COMMAND)
    parent_table = fake.install(monkeypatch)
    parent_table.parents()
    fake.table.pop(CHILD)
    fake.table[GRANDCHILD] = (SYSTEM_PROCESS_ID, GRANDCHILD_COMMAND)

    assert parent_table.parents()[GRANDCHILD] == SYSTEM_PROCESS_ID
    assert fake.parent_reads[ROOT] == 1
    fake.clock += process_parents.STALE_SECONDS
    parent_table.parents()
    assert fake.parent_reads[ROOT] == READS_AFTER_PAUSE
