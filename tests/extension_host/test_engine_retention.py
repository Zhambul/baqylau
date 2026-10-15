# Copyright (c) 2026 Zhambyl Yermagambet
"""Remove old journals in one batch for each engine wake, and set the next wake."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from core.work_queue import WorkKind
from engine import worker
from engine.extension_services import EngineExtensionServices
from repository.contract.interpretations import JournalRetention
from tests.extension_host import source_engine_fixture as engines

ENGINE_NOW = 1000


@pytest.mark.parametrize(
    ("removed", "delay"),
    [
        (worker.JOURNAL_BATCH, worker.BACKLOG_SECONDS),
        (worker.JOURNAL_BATCH - 1, worker.RETENTION_INTERVAL_SECONDS),
    ],
)
def test_batch_size_sets_the_next_wake(monkeypatch: pytest.MonkeyPatch, removed: int, delay: float) -> None:
    """A full batch asks for the next batch soon; a smaller batch waits for the interval."""
    case = engines.engine(monkeypatch)
    retention = Mock(spec=JournalRetention)
    retention.remove_journals.return_value = removed
    case.worker.extension_services = EngineExtensionServices(journals=retention)

    case.run({WorkKind.RETENTION})

    retention.remove_journals.assert_called_once_with(
        ENGINE_NOW - worker.JOURNAL_LIFETIME_SECONDS, worker.JOURNAL_BATCH,
    )
    case.queue.set_deadline.assert_called_once_with(WorkKind.RETENTION, delay, worker.RETENTION_KEY)


def test_retention_waits_for_raw_input(monkeypatch: pytest.MonkeyPatch) -> None:
    """A batch holds the engine thread, so it waits while raw input waits for its translation."""
    case = engines.engine(monkeypatch)
    retention = Mock(spec=JournalRetention)
    case.worker.extension_services = EngineExtensionServices(journals=retention)
    case.worker._raw_share.waiting = True  # noqa: SLF001 -- The state of the last raw stage.

    case.run({WorkKind.RETENTION})

    retention.remove_journals.assert_not_called()
    case.queue.set_deadline.assert_called_once_with(WorkKind.RETENTION, worker.BACKLOG_SECONDS, worker.RETENTION_KEY)


def test_core_engine_has_no_retention(monkeypatch: pytest.MonkeyPatch) -> None:
    """A core engine without the journal store does no retention work."""
    case = engines.engine(monkeypatch)

    case.run({WorkKind.RETENTION})

    case.queue.set_deadline.assert_not_called()
