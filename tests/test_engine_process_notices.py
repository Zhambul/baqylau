# Copyright (c) 2026 Zhambyl Yermagambet
"""Sample the terminal windows again only after a process exit, not after each file write.

Each sample reads the whole process table. Agents write many files each
second, and before, each write notice made a new sample: about one fifth of
the engine time was in the process scan.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

from core.work_queue import WorkKind
from engine import work_batch
from engine.interpret import loop, output_source, resumes
from tests.extension_host import source_engine_fixture as engines

if TYPE_CHECKING:
    import pytest

FILE_NOTICES = 10
NOW = 100.0


def test_file_notices_share_one_window_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ten source reads in the same second use one sample of the windows."""
    terminal = Mock(windows=Mock(return_value=()))
    interpreter = Mock(spec=loop.Interpreter)
    interpreter.terminal_snapshots = loop.TerminalSnapshotSampler(terminal, clock=lambda: NOW)
    interpreter.dependencies = Mock(runtime=Mock(clock=Mock(return_value=NOW)))
    interpreter.puller = Mock()
    monkeypatch.setattr(output_source, "expire", Mock())
    monkeypatch.setattr(resumes, "discover_resumes", Mock())

    for _ in range(FILE_NOTICES):
        loop.Interpreter.read_sources(interpreter)

    assert terminal.windows.call_count == 1
    assert interpreter.puller.pull.call_count == FILE_NOTICES


def test_process_notice_clears_the_window_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    """A process exit notice clears the sample before the source read of the same pass."""
    engine = engines.engine(monkeypatch)
    engine.interpreter.terminal_snapshots = Mock()
    order = Mock()
    order.attach_mock(engine.interpreter.terminal_snapshots.invalidate, "invalidate")
    order.attach_mock(engine.interpreter.read_sources, "read_sources")

    engine.run({WorkKind.PROCESSES})

    assert [call[0] for call in order.mock_calls] == ["invalidate", "read_sources"]


def test_process_notice_reads_the_sources() -> None:
    """A process exit is a source notice too."""
    assert WorkKind.SOURCES in work_batch.ready_stages({WorkKind.PROCESSES})
