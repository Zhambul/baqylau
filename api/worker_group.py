# Copyright (c) 2026 Zhambyl Yermagambet
"""Own the daemon worker threads, and stop them and their resources in a fixed time."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from api.worker_plans import WorkerPlan
from app.provider_harness_sessions import HookRecorder
from extensions.manager_contract import ExtensionManager
from terminal.contract import TerminalPlugin
from terminal.panes.reaction_thread import PANES_THREAD, PaneReactionThread

# The worker threads and the queued pane actions get this time together to
# stop. Before them, the HTTP server takes up to its graceful shutdown time
# (3 s), and launchd and the e2e kit end a daemon that takes 15 s or more. A
# busy terminal can hold one call of the engine for seconds: a read of its
# windows can wait 5.5 s.
STOP_SECONDS = 8.0


@dataclass
class ManagedWorker:
    """Own one daemon worker thread."""

    stop_event: threading.Event
    thread: threading.Thread
    plan: WorkerPlan

    @classmethod
    def start(cls, worker_plan: WorkerPlan) -> ManagedWorker:
        """Start the thread of a worker plan.

        Returns:
            The worker that owns the started thread.

        """
        stop_event = threading.Event()
        thread = threading.Thread(
            target=worker_plan.run,
            args=(stop_event,),
            daemon=True,
            name=worker_plan.name,
        )
        thread.start()
        return cls(stop_event, thread, worker_plan)

    def stop(self) -> None:
        """Ask the worker to stop."""
        self.stop_event.set()
        if self.plan.stop is not None:
            self.plan.stop()

    def join(self, deadline: float) -> bool:
        """Wait for the thread to stop, at most until the deadline.

        Returns:
            False when a worker that must stop is still running.

        """
        self.thread.join(timeout=_time_left(deadline))
        return not (self.thread.is_alive() and self.plan.requires_join)


@dataclass
class WorkerGroup:
    """Own the daemon worker threads and the resources that they use."""

    workers: tuple[ManagedWorker, ...]
    model_terminal: TerminalPlugin
    panes: PaneReactionThread
    terminal_plugin: TerminalPlugin
    extensions: ExtensionManager
    hook_recorder: HookRecorder

    def start(self, plans: tuple[WorkerPlan, ...]) -> None:
        """Retain each started thread if a later thread fails to start."""
        try:
            for plan in plans:
                self.workers += (ManagedWorker.start(plan),)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Stop the workers, then close their resources in the stop time.

        The workers that must stop get the time first, then the queued pane
        actions. A worker that need not stop, such as a usage read that waits
        for a harness process, gets only the time that is left. Before, it could
        use all of the time, and then an idle pane thread did not stop.

        Raises:
            RuntimeError: When a worker or the pane thread did not stop in time.

        """
        deadline = time.monotonic() + STOP_SECONDS
        for worker in self.workers:
            worker.stop()
        # A naming call can wait on a native model process. Close its private
        # terminal first so the worker can observe cancellation.
        self.model_terminal.close()
        running = self._join_required(deadline)
        if not running:
            # The engine adds no pane facts now. Finish the queued pane actions
            # before their terminal closes, in the stop time that is left.
            if not self.panes.close(_time_left(deadline)):
                running.append(PANES_THREAD)
            for worker in self.workers:
                worker.join(deadline)
            self.terminal_plugin.close()
            self.extensions.close()
        # The daemon replied to these hooks, and the hooks have no file to read
        # again. So the last deliveries are written also when a worker did not
        # stop, and before the database closes.
        self.hook_recorder.close()
        if running:
            names = ", ".join(running)
            message = f"daemon worker did not stop: {names}"
            raise RuntimeError(message)

    def _join_required(self, deadline: float) -> list[str]:
        """Wait for the workers that must stop, at most until the deadline.

        Returns:
            The names of the workers that must stop and still run.

        """
        return [
            managed.plan.name
            for managed in self.workers
            if managed.plan.requires_join and not managed.join(deadline)
        ]


def _time_left(deadline: float) -> float:
    return max(0, deadline - time.monotonic())
