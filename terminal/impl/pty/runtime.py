# Copyright (c) 2026 Zhambyl Yermagambet
"""Control the PTY device and the process tree that uses it."""

from __future__ import annotations

import contextlib
import fcntl
import os
import pty
import signal
import struct
import termios
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    from collections.abc import Mapping

type ObservedProcess = psutil.Process
type RunningProcess = psutil.Popen


def resize(descriptor: int, columns: int, lines: int) -> None:
    """Set the PTY device size."""
    size = struct.pack("HHHH", lines, columns, 0, 0)
    fcntl.ioctl(descriptor, termios.TIOCSWINSZ, size)


def open_process(
    command: tuple[str, ...],
    working_directory: str,
    environment: Mapping[str, str],
    columns: int,
    lines: int,
) -> tuple[RunningProcess, int]:
    """Open a PTY and start a process in a new session.

    A failed start closes both PTY descriptors and gives its error to the
    caller with the cause: an OSError when the operating system refuses the
    process, or a ValueError when an argument or an environment value holds a
    NUL. The cause is kept because a launch that fails only under load — no
    descriptors, no processes — cannot be told apart from a missing program
    without it.

    Returns:
        The process and its PTY descriptor.

    """
    controller, program_side = pty.openpty()
    resize(program_side, columns, lines)
    try:
        process = psutil.Popen(
            command,
            cwd=working_directory or None,
            env=environment,
            stdin=program_side,
            stdout=program_side,
            stderr=program_side,
            start_new_session=True,
        )
    except BaseException:
        os.close(controller)
        raise
    finally:
        # The process has its own copy of the program side.
        os.close(program_side)
    return process, controller


def close_process_tree(
    process: psutil.Popen,
    descriptor: int,
    descendants: list[ObservedProcess],
    process_timeout: float,
    descendant_timeout: float,
) -> None:
    """Stop the root process, its group, and all stored descendants."""
    _stop_root_process(process, process_timeout)
    for child in reversed(descendants):
        with contextlib.suppress(psutil.Error, OSError, SystemError):
            if child.is_running():
                child.terminate()
    _gone, alive = psutil.wait_procs(descendants, timeout=descendant_timeout)
    for child in alive:
        with contextlib.suppress(psutil.Error, OSError, SystemError):
            child.kill()
    if alive:
        psutil.wait_procs(alive, timeout=descendant_timeout)
    with contextlib.suppress(OSError):
        os.close(descriptor)


def _stop_root_process(
    process: psutil.Popen,
    timeout: float,
) -> None:
    if process.poll() is not None:
        # A child that ignores the hangup stays in the group after the root ends. The
        # root started a new session, so its process ID is the ID of its group.
        with contextlib.suppress(OSError):
            os.killpg(process.pid, signal.SIGTERM)
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except OSError:
        process.kill()
    try:
        process.wait(timeout=timeout)
    except psutil.TimeoutExpired:
        process.kill()
