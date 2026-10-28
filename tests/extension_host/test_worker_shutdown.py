# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the extension manager owned until its engine consumer actually stops."""

from contextlib import ExitStack
from functools import partial
from threading import Event, Thread, Timer
from unittest.mock import Mock, patch

import pytest

from api import worker_group
from api.worker_plans import WorkerPlan
from extensions.manager_contract import ExtensionManager
from harness.hooks.recorder import OrderedHookRecorder
from tests.extension_host import worker_shutdown_fixture as fixture

# A busy Kitty held an engine stage this long after the stop (an `ls` that
# waits for the kitten program). The old stop waited 2 s.
SLOW_STAGE_SECONDS = 2.5
# A short stop time, so that a held pane action ends the stop at once.
HELD_STOP_SECONDS = 0.2
# A pane action that ends in the stop time.
SHORT_PANE_SECONDS = 0.05


def test_engine_join_failure_retains_manager() -> None:
    """A timed-out engine join cannot be reported as safe extension shutdown."""
    released = Event()
    manager = Mock(spec=ExtensionManager)
    worker = fixture.held_worker(released)
    group = fixture.worker_group(manager, (worker,))
    with ExitStack() as cleanup:
        cleanup.callback(worker.thread.join, 5)
        cleanup.callback(released.set)
        with patch.object(worker.thread, "join"), pytest.raises(RuntimeError, match="held-engine"):
            group.close()
        manager.close.assert_not_called()
        released.set()
        group.close()
        manager.close.assert_called_once()


def test_stuck_engine_still_closes_hook_recorder() -> None:
    """A stuck engine does not stop the hook recorder from writing its last deliveries.

    The daemon replied to these hooks, and a hook has no file to read again.
    """
    released = Event()
    recorder = Mock(spec=OrderedHookRecorder)
    worker = fixture.held_worker(released)
    group = fixture.worker_group(Mock(spec=ExtensionManager), (worker,), recorder)
    with ExitStack() as cleanup:
        cleanup.callback(worker.thread.join, 5)
        cleanup.callback(released.set)
        with patch.object(worker.thread, "join"), pytest.raises(RuntimeError, match="held-engine"):
            group.close()
        recorder.close.assert_called_once()


def test_slow_engine_stage_still_closes_manager() -> None:
    """An engine stage that a busy terminal holds for seconds ends, and the stop closes every resource."""
    released = Event()
    manager = Mock(spec=ExtensionManager)
    worker = fixture.held_worker(released)
    group = fixture.worker_group(manager, (worker,))
    release = Timer(SLOW_STAGE_SECONDS, released.set)
    release.start()

    group.close()

    manager.close.assert_called_once()


def test_held_pane_action_ends_the_stop_in_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """A pane action that a busy terminal holds does not keep the daemon from its stop.

    The hook recorder and the extension manager close in the stop time.
    """
    monkeypatch.setattr(worker_group, "STOP_SECONDS", HELD_STOP_SECONDS)
    released = Event()
    manager = Mock(spec=ExtensionManager)
    recorder = Mock(spec=OrderedHookRecorder)
    group = fixture.worker_group(manager, hook_recorder=recorder, panes=fixture.held_pane_thread(released))
    with ExitStack() as cleanup:
        cleanup.callback(released.set)
        with pytest.raises(RuntimeError, match="baqylau-panes"):
            group.close()
    manager.close.assert_called_once()
    recorder.close.assert_called_once()


def test_slow_usage_read_leaves_time_to_panes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A usage read that waits for a harness process does not take the stop time of the pane actions.

    Before, the stop waited for each worker until its end, so the queued pane
    actions got no time: "daemon worker did not stop: baqylau-panes".
    """
    monkeypatch.setattr(worker_group, "STOP_SECONDS", HELD_STOP_SECONDS)
    released = Event()
    usage = worker_group.ManagedWorker.start(
        WorkerPlan("held-usage", partial(fixture.wait_for_release, released)),
    )
    panes = fixture.held_pane_thread(Event(), SHORT_PANE_SECONDS)
    group = fixture.worker_group(Mock(spec=ExtensionManager), (usage,), panes=panes)
    with ExitStack() as cleanup:
        cleanup.callback(usage.thread.join, 5)
        cleanup.callback(released.set)
        group.close()


def test_partial_worker_start_is_cleaned() -> None:
    """A later thread-start failure stops the earlier engine and closes its manager."""
    manager = Mock(spec=ExtensionManager)
    group = fixture.worker_group(manager)
    plans = (
        WorkerPlan("first-engine", fixture.wait_for_stop, requires_join=True),
        WorkerPlan("failed-thread", fixture.wait_for_stop),
    )
    started: list[Thread] = []
    starting = partial(fixture.start_once, Thread.start, started)
    with (
        patch.object(Thread, "start", autospec=True, side_effect=starting),
        pytest.raises(RuntimeError, match="injected thread"),
    ):
        group.start(plans)
    assert len(started) == 1 and not started[0].is_alive()
    manager.close.assert_called_once()
