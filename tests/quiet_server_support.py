# Copyright (c) 2026 Zhambyl Yermagambet
"""Serve a small application with the daemon's HTTP server and count its waits."""

from __future__ import annotations

import asyncio
import contextlib
import selectors
import socket
import threading
import time
from typing import TYPE_CHECKING

import uvicorn

from api.quiet_server import QuietServer

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.types import Receive, Scope, Send

START_TIMEOUT_SECONDS = 5.0
POLL_SECONDS = 0.01
STOP_TIMEOUT_SECONDS = 5.0


class CountingSelector(selectors.DefaultSelector):
    """Count the waits of an event loop."""

    def __init__(self) -> None:
        """Start with no wait."""
        super().__init__()
        self.waits = 0

    def select(self, timeout: float | None = None) -> list[tuple[selectors.SelectorKey, int]]:
        """Count one wait and wait.

        Returns:
            The ready keys.

        """
        self.waits += 1
        return super().select(timeout)


async def _application(scope: Scope, _receive: Receive, send: Send) -> None:
    if scope["type"] != "http":
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def server() -> QuietServer:
    """Make a server for a small application with no lifespan.

    Returns:
        The server.

    """
    return QuietServer(uvicorn.Config(_application, lifespan="off", log_level="warning"))


def wait_until_started(quiet_server: QuietServer) -> None:
    """Wait until the server accepts requests."""
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while not quiet_server.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(POLL_SECONDS)


@contextlib.contextmanager
def served(quiet_server: QuietServer, selector: CountingSelector) -> Iterator[int]:
    """Serve on a thread with a counted event loop, and stop at the end.

    Yields:
        The bound port.

    """
    bound = socket.create_server(("127.0.0.1", 0))
    serve = quiet_server.serve(sockets=[bound])
    thread = threading.Thread(
        target=asyncio.run, args=(serve,), kwargs={"loop_factory": lambda: asyncio.SelectorEventLoop(selector)},
    )
    thread.start()
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(bound.close)
        cleanup.callback(thread.join, STOP_TIMEOUT_SECONDS)
        cleanup.callback(setattr, quiet_server, "should_exit", True)  # noqa: FBT003 -- The stop request is a flag.
        wait_until_started(quiet_server)
        yield bound.getsockname()[1]
    assert not thread.is_alive()
