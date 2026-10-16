# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that the canonical stage runs once for each commit of facts, and not for a pass with no fact."""

from __future__ import annotations

from threading import Event
from typing import TYPE_CHECKING
from unittest.mock import Mock

from core import input_events
from core.work_queue import WorkKind, WorkQueue
from engine import extension_services, worker
from engine.interpret.loop import Interpreter
from engine.react.loop import ReactionLoop

if TYPE_CHECKING:
    import pytest

CHECK_KEY = "test check"
# The engine takes its one pass, then an empty set ends its run.
RAW_PASS = 1
END_OF_RUN = 2


class _OnePassQueue(WorkQueue):
    """Give the engine one raw pass and end its run; later takes read the notices that came after it."""

    def __init__(self) -> None:
        super().__init__()
        self.passes = 0

    def take(self) -> set[WorkKind]:
        self.passes += 1
        if self.passes == RAW_PASS:
            # The engine puts a notice for each stage when it starts; this pass is a raw notice only.
            super().take()
            return {WorkKind.RAW}
        if self.passes == END_OF_RUN:
            return set()
        return super().take()


def _left(queue: WorkQueue) -> set[WorkKind]:
    """Read the notices that wait after the pass.

    Returns:
        The stages with a notice.

    """
    queue.schedule(WorkKind.RETENTION, 0, key=CHECK_KEY)
    return queue.take() - {WorkKind.RETENTION}


class _Translation:
    """Translate one raw event; a commit with facts puts its notice after the commit, as the store does."""

    def __init__(self, queue: WorkQueue, *, commits_facts: bool) -> None:
        self.queue = queue
        self.commits_facts = commits_facts
        self.translated = 0

    def translate(self) -> bool:
        self.translated += 1
        if self.translated > 1:
            return False
        if self.commits_facts:
            self.queue.put(WorkKind.CANONICAL)
        return True


def _engine(
    monkeypatch: pytest.MonkeyPatch, queue: _OnePassQueue, reactions: Mock, *, commits_facts: bool,
) -> worker.EngineWorker:
    interpreter = Mock(spec=Interpreter)
    interpreter.puller = Mock()
    interpreter.failures = Mock()
    interpreter.translation = _Translation(queue, commits_facts=commits_facts)
    monkeypatch.setattr("engine.worker.InputEvents", Mock(return_value=Mock(spec=input_events.InputEvents)))
    return worker.EngineWorker(interpreter, reactions, queue, (), extension_services.EngineExtensionServices())


def test_facts_fold_in_their_own_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fold the facts of the raw stage in the same pass, and leave no notice for an empty pass."""
    queue = _OnePassQueue()
    reactions = Mock(spec=ReactionLoop)

    _engine(monkeypatch, queue, reactions, commits_facts=True).run(Event())

    reactions.drain.assert_called_once()
    assert WorkKind.CANONICAL not in _left(queue)


def test_later_commit_wakes_the_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the notice of a fact that commits after the stage started to read."""
    queue = _OnePassQueue()
    reactions = Mock(spec=ReactionLoop)
    reactions.drain.side_effect = lambda *_arguments: queue.put(WorkKind.CANONICAL)

    _engine(monkeypatch, queue, reactions, commits_facts=True).run(Event())

    reactions.drain.assert_called_once()
    assert WorkKind.CANONICAL in _left(queue)


def test_pass_with_no_fact_runs_no_drain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run no canonical stage after a raw stage that committed no fact."""
    queue = _OnePassQueue()
    reactions = Mock(spec=ReactionLoop)

    _engine(monkeypatch, queue, reactions, commits_facts=False).run(Event())

    reactions.drain.assert_not_called()
    assert not _left(queue)
