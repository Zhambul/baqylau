# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a running process again only after a kernel exit notice, when the kernel watches its exit.

Before, each source pass read the status of each running harness process,
and on a busy daemon this read was about 10% of the engine time.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING
from unittest.mock import Mock

from core.work_queue import WorkKind
from engine.interpret import liveness
from tests.extension_host import source_engine_fixture as engines

if TYPE_CHECKING:
    import pytest

IDENTITY = "claude_code:liveness:session:4321"
PROCESS_ID = 4321
PROCESS_NAME = "claude"
PASSES = 3


def _probe(monkeypatch: pytest.MonkeyPatch, *, running: bool = True) -> tuple[liveness.ProcessProbe, Mock]:
    status = Mock(return_value=running)
    monkeypatch.setattr(liveness, "process_alive", Mock(return_value=running))
    monkeypatch.setattr(liveness, "process_is_alive", status)
    return liveness.ProcessProbe(), status


def test_watched_process_waits_for_exit_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    """A watched live process needs no status read on each pass; an exit notice reads it again."""
    probe, status = _probe(monkeypatch)
    probe.exit_watched = frozenset((PROCESS_ID,))
    for _ in range(PASSES):
        assert probe.alive(IDENTITY, PROCESS_ID, PROCESS_NAME)
    status.assert_not_called()
    probe.exited()
    status.return_value = False
    assert not probe.alive(IDENTITY, PROCESS_ID, PROCESS_NAME)
    status.assert_called_once_with(PROCESS_ID)


def test_unwatched_process_is_read_on_each_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no exit notice for the process, each probe reads its status."""
    probe, status = _probe(monkeypatch)
    for _ in range(PASSES):
        assert probe.alive(IDENTITY, PROCESS_ID, PROCESS_NAME)
    # The first probe checks the name; each later probe reads the status.
    assert status.call_count == PASSES - 1


def test_dead_process_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    """A process that is not alive is read again on the next pass."""
    probe, _status = _probe(monkeypatch, running=False)
    probe.exit_watched = frozenset((PROCESS_ID,))
    assert not probe.alive(IDENTITY, PROCESS_ID, PROCESS_NAME)
    liveness.process_alive.return_value = True  # type: ignore[attr-defined]
    assert probe.alive(IDENTITY, PROCESS_ID, PROCESS_NAME)


def test_exit_notice_clears_the_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """The engine clears the probe memory on an exit notice, before the source read of the same pass."""
    engine = engines.engine(monkeypatch)
    interpreter = engine.interpreter
    interpreter.terminal_snapshots = Mock()
    order: list[str] = []
    probe = interpreter.puller.process_probe
    probe.exited.side_effect = partial(order.append, "exited")
    interpreter.read_sources.side_effect = partial(order.append, "read_sources")

    engine.run({WorkKind.PROCESSES})

    assert order == ["exited", "read_sources"]


def test_source_pass_names_the_watched_processes(monkeypatch: pytest.MonkeyPatch) -> None:
    """The probe keeps a live process only while the kernel watches its exit."""
    engine = engines.engine(monkeypatch)
    session = Mock(harness_process_id=PROCESS_ID, source_reference="/tmp/project/session.jsonl")  # noqa: S108
    repositories = engine.interpreter.dependencies.repositories
    repositories.sessions.watchable.return_value = (session,)
    repositories.shell_output.find_for_session.return_value = ()

    engine.run({WorkKind.SOURCES})

    engine.inputs.watch_processes.assert_called_with({PROCESS_ID})
    probe = engine.interpreter.puller.process_probe
    assert probe.exit_watched == frozenset((PROCESS_ID,))
