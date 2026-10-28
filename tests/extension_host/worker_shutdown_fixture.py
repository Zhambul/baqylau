# Copyright (c) 2026 Zhambyl Yermagambet
"""Supply controlled thread starts and stop conditions for resource-order tests."""

from collections.abc import Callable
from functools import partial
from threading import Event, Thread, Timer
from unittest.mock import Mock

from api.worker_group import ManagedWorker, WorkerGroup
from api.worker_plans import WorkerPlan
from extensions.manager_contract import ExtensionManager
from harness.hooks.recorder import OrderedHookRecorder
from terminal.contract import TerminalPlugin
from terminal.panes.reaction_thread import PaneReactionThread
from tests import foundation_test_events


def worker_group(
    manager: ExtensionManager,
    selected: tuple[ManagedWorker, ...] = (),
    hook_recorder: OrderedHookRecorder | None = None,
    panes: PaneReactionThread | None = None,
) -> WorkerGroup:
    """Keep terminal doubles separate from the real thread ownership logic.

    Returns:
        A real worker group with only the terminal boundary replaced.

    """
    terminal = Mock(spec=TerminalPlugin)
    model_terminal = Mock(spec=TerminalPlugin)
    pane_thread = Mock(spec=PaneReactionThread) if panes is None else panes
    recorder = Mock(spec=OrderedHookRecorder) if hook_recorder is None else hook_recorder
    return WorkerGroup(selected, model_terminal, pane_thread, terminal, manager, recorder)


def held_worker(released: Event) -> ManagedWorker:
    """Create an actual engine thread with a controlled release condition.

    Returns:
        The private thread owner under direct resource-order test.

    """
    plan = WorkerPlan("held-engine", partial(wait_for_release, released), requires_join=True)
    return ManagedWorker.start(plan)


def held_pane_thread(released: Event, release_seconds: float | None = None) -> PaneReactionThread:
    """Create an actual pane thread whose queued pane action waits for a release, like a busy terminal.

    With `release_seconds`, the release comes after that time.

    Returns:
        The pane thread with one pane action in progress.

    """
    if release_seconds is not None:
        Timer(release_seconds, released.set).start()
    panes = Mock()
    panes.react.side_effect = partial(_wait_for_pane_release, released)
    pane_thread = PaneReactionThread(panes, Mock())
    pane_thread.react(foundation_test_events.session_started_event())
    return pane_thread


def wait_for_stop(stop: Event) -> None:
    """Leave when the production stop event is set."""
    stop.wait()


def wait_for_release(released: Event, _stop: Event) -> None:
    """Keep a held engine alive until the test releases it."""
    released.wait()


def start_once(original: Callable[[Thread], None], started: list[Thread], thread: Thread) -> None:
    """Fail a later start after the first actual thread is running.

    Raises:
        RuntimeError: When the test reaches the second thread start.

    """
    if started:
        message = "injected thread start failure"
        raise RuntimeError(message)
    started.append(thread)
    original(thread)


def _wait_for_pane_release(released: Event, _fact: object) -> None:
    released.wait()
