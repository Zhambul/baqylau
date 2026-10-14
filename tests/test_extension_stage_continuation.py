# Copyright (c) 2026 Zhambyl Yermagambet
"""Each bounded extension stage starts its own next pass while it reads facts.

A pass reads at most one page of each scope. A history switch sets the
cursors of a session to 0, so one scope can have thousands of facts to read
again. Before this rule, the live projection read one page and then waited for
an unrelated fact to wake the engine.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import Mock

from core.work_queue import WorkKind, WorkQueue
from engine import observer_stage, projection_stage
from extensions import projector_packages
from tests import projection_pass_case as case, projection_pass_fixture as fixture

if TYPE_CHECKING:
    import pytest

    from repository.impl.sqlite.connection import SqliteDatabase

FACTS = 1200
# Three full pages, then one empty pass that ends the chain.
PASSES = 4
HEAD_SQL = "INSERT INTO canonical_scope_heads(history_revision, scope, head_cursor) VALUES('default', ?, ?)"
NO_PACKAGES = Mock(packages=())


def _next_pass_asked(queue: Mock) -> bool:
    """Tell if the last pass asked for one more CANONICAL pass, and forget its requests.

    Returns:
        True when the pass set a CANONICAL deadline.

    """
    deadlines = queue.set_deadline.call_args_list
    queue.reset_mock()
    return any(_wakes_canonical(*deadline.args) for deadline in deadlines)


def _wakes_canonical(work_kind: WorkKind, delay: float | None, _key: str) -> bool:
    return work_kind is WorkKind.CANONICAL and delay is not None


def _projecting_worker(main: SqliteDatabase) -> Mock:
    """Build an engine worker whose projection pass has one scope with many facts.

    Returns:
        The worker with a work queue double.

    """
    with main.write() as connection:
        connection.execute(HEAD_SQL, (fixture.SCOPE.model_dump_json(), FACTS))
    cursors = range(1, FACTS + 1)
    stored = tuple(fixture.fact(str(cursor), cursor) for cursor in cursors)
    projections = replace(case.build_pass(main), facts=fixture.FakeFacts(stored))
    services = Mock(health=None, projections=projections)
    return Mock(work_queue=Mock(spec=WorkQueue), extension_services=services)


def test_projection_reads_a_long_scope(main: SqliteDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read a long scope page by page with no new fact, then stop after the first empty pass."""
    package = case.package()
    # The registry selection is not under test: the stage gets this one projector package.
    monkeypatch.setattr(projector_packages, "projector_packages", lambda _packages: (package,))
    engine_worker = _projecting_worker(main)

    passes = 1
    projection_stage.project(engine_worker, NO_PACKAGES)
    while _next_pass_asked(engine_worker.work_queue) and passes < PASSES:
        passes += 1
        projection_stage.project(engine_worker, NO_PACKAGES)

    store = engine_worker.extension_services.projections.store
    assert store.committed_cursor(fixture.OWNER, fixture.SCOPE, "default", "default") == FACTS
    assert passes == PASSES
    assert not _next_pass_asked(engine_worker.work_queue)


def test_observer_stage_continues_while_it_reads() -> None:
    """Ask for the next pass after a page of facts, and clear the wake after a pass that read nothing."""
    queue = Mock(spec=WorkQueue)
    services = Mock(health=None)
    services.observers.run_selected.side_effect = (observer_stage.OBSERVER_SCOPE_LIMIT, 0)
    engine_worker = Mock(work_queue=queue, extension_services=services)

    observer_stage.observe(engine_worker, NO_PACKAGES)
    assert _next_pass_asked(queue)
    observer_stage.observe(engine_worker, NO_PACKAGES)
    assert queue.set_deadline.call_args.args[:2] == (WorkKind.CANONICAL, None)
