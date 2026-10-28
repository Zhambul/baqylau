# Copyright (c) 2026 Zhambyl Yermagambet
"""Stop a test host when the test process that started it ends without its cleanup.

A killed test run cannot stop its hosts, and a host that keeps running keeps
its extension workers. The host waits for its parent to end and stops itself
with the same signal that a normal stop sends.

A harness CLI in a closed Kitty tab is not a process of the host. The
OpenCode2 beta (0.0.0-beta-19242) sometimes stays after its tab closed, and
then it ignores SIGHUP and SIGTERM: two of them ran for 1 and 10 hours with
their servers after e2e runs. So each process that still works in a test
directory at the end of a worker is killed.
"""

import contextlib
import multiprocessing
import os
import signal
import threading
import warnings
from multiprocessing.process import BaseProcess
from pathlib import Path

import psutil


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


def kill_processes_in(directory: Path) -> tuple[str, ...]:
    """Kill each process that works in the directory, with its child processes, and warn about them.

    Returns:
        The commands of the processes that worked in the directory.

    """
    killed: list[str] = []
    for process in psutil.process_iter(["cwd", "cmdline"]):
        working_directory = process.info.get("cwd")
        if not working_directory or not Path(working_directory).is_relative_to(directory):
            continue
        with contextlib.suppress(psutil.Error):
            for member in (*process.children(recursive=True), process):
                member.kill()
            killed.append(" ".join(process.info.get("cmdline") or ()))
    if killed:
        warnings.warn(f"killed processes that stayed in a test directory: {killed}", stacklevel=2)
    return tuple(killed)
