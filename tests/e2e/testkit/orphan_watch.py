# Copyright (c) 2026 Zhambyl Yermagambet
"""Stop a test host when the test process that started it ends without its cleanup.

A killed test run cannot stop its hosts, and a host that keeps running keeps
its extension workers. The host waits for its parent to end and stops itself
with the same signal that a normal stop sends.
"""

import multiprocessing
import os
import signal
import threading
from multiprocessing.process import BaseProcess


def stop_when_orphaned() -> None:
    """Start a thread that stops this process when its parent process ends."""
    parent = multiprocessing.parent_process()
    if parent is None:
        return
    watcher = threading.Thread(target=_watch, args=(parent,), daemon=True)
    watcher.start()


def _watch(parent: BaseProcess) -> None:
    # The parent keeps one end of a pipe to this process open until it ends.
    # So the wait ends when the parent ends, and the thread has no timer.
    parent.join()
    os.kill(os.getpid(), signal.SIGTERM)
