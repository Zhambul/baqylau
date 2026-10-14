# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer psutil from a fixed process table, and count each parent and command read."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import psutil

from terminal import process_parents, processes

if TYPE_CHECKING:
    import pytest

# The system process is its own parent, and an orphan moves to it.
SYSTEM_PROCESS_ID = 0
SYSTEM = (SYSTEM_PROCESS_ID, ("system",))

# The parent and the command of one process; a command of None is protected.
type ProcessRow = tuple[int, tuple[str, ...] | None]


@dataclass
class FakeProcesses:
    """Keep the process table and the reads of it."""

    table: dict[int, ProcessRow]
    clock: float = 0
    parent_reads: Counter[int] = field(default_factory=Counter)
    command_reads: Counter[int] = field(default_factory=Counter)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> process_parents.ParentTable:
        """Use this table for psutil and a new parent table.

        Returns:
            The parent table that the samples use.

        """
        self.table[SYSTEM_PROCESS_ID] = SYSTEM
        monkeypatch.setattr(psutil, "pids", lambda: sorted(self.table))
        monkeypatch.setattr(psutil, "Process", self.process)
        parent_table = process_parents.ParentTable(lambda: self.clock)
        monkeypatch.setattr(processes, "_PARENTS", parent_table)
        return parent_table

    def process(self, process_id: int) -> FakeProcess:
        """Open one process of the table.

        Returns:
            The process.

        Raises:
            NoSuchProcess: If the process is not in the table.

        """
        if process_id not in self.table:
            raise psutil.NoSuchProcess(process_id)
        return FakeProcess(self, process_id)


@dataclass(frozen=True)
class FakeProcess:
    """Read one process of the fake table."""

    processes: FakeProcesses
    process_id: int

    def ppid(self) -> int:
        """Count the read and return the parent.

        Returns:
            The parent process id.

        """
        self.processes.parent_reads[self.process_id] += 1
        return self.processes.table[self.process_id][0]

    def as_dict(self, attrs: tuple[str, ...]) -> dict[str, list[str]]:
        """Count the read and return the command.

        Returns:
            The command for each asked attribute.

        Raises:
            SystemError: If the process is protected.

        """
        self.processes.command_reads[self.process_id] += 1
        command = self.processes.table[self.process_id][1]
        if command is None:
            message = "protected process"
            raise SystemError(message)
        return {attribute: list(command) for attribute in attrs}
