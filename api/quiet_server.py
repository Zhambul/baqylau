# Copyright (c) 2026 Zhambyl Yermagambet
"""Serve HTTP with no timer while the daemon is idle."""

# Uvicorn's own main loop wakes the event loop ten times each second. Each
# wake looks for a stop request, and each tenth wake makes a new date header.
# An idle daemon then wakes 600 times each minute for nothing. This server
# wakes for a stop request only, and a response makes its date header when it
# starts. The daemon does not use the uvicorn options that need the timer:
# `limit_max_requests` and `callback_notify`.
from __future__ import annotations

import asyncio
import contextlib
import time
from email.utils import formatdate
from functools import partial
from typing import TYPE_CHECKING

import uvicorn
from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol
from uvicorn.server import ServerState
from websockets.exceptions import InvalidState

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI


class _DashboardWebSocket(WebSocketsSansIOProtocol):
    """Allow a browser and the daemon to close the connection at the same time."""

    def shutdown(self) -> None:
        """Finish the transport if the browser has already started the close."""
        try:
            super().shutdown()
        except InvalidState:
            # Uvicorn can send a second close before connection_lost removes
            # this peer from its list. The first close is sufficient.
            self.transport.close()


class _CurrentHeaders(ServerState):
    """Make the date header when a request asks for the headers of its response."""

    def __init__(self, config: uvicorn.Config) -> None:
        """Start with no headers; the first request makes them."""
        self._config = config
        self._second = -1
        self._headers = list(config.encoded_headers)
        super().__init__()

    @property
    def default_headers(self) -> list[tuple[bytes, bytes]]:  # raw-record: the header type of uvicorn
        """The date header of the current second, if configured, and the configured headers."""
        second = int(time.time())
        if second != self._second:
            headers = list(self._config.encoded_headers)
            if self._config.date_header:
                date = formatdate(second, usegmt=True).encode()
                headers.insert(0, (b"date", date))
            self._headers = headers
            self._second = second
        return self._headers

    @default_headers.setter
    def default_headers(self, _headers: list[tuple[bytes, bytes]]) -> None:  # raw-record: the header type of uvicorn
        """Ignore the start value: the getter makes the headers."""


class QuietServer(uvicorn.Server):
    """Wake the event loop only when a stop request comes.

    A signal interrupts the wait of the main thread, and Python runs the
    uvicorn signal handler there. The handler sets `should_exit`, and that
    wakes the loop. A test server on another thread sets `should_exit` too.
    """

    def __init__(self, config: uvicorn.Config) -> None:
        """Make a server whose stop request wakes its event loop."""
        self._wake: Callable[[], object] | None = None
        self._should_exit = False
        super().__init__(config)
        self.server_state = _CurrentHeaders(config)

    @property
    def should_exit(self) -> bool:
        """True after a stop request."""
        return self._should_exit

    @should_exit.setter
    def should_exit(self, should_exit: bool) -> None:
        """Keep a stop request and wake the main loop."""
        self._should_exit = should_exit
        if should_exit and self._wake is not None:
            self._wake()

    async def main_loop(self) -> None:
        """Wait for a stop request with no timer."""
        loop = asyncio.get_running_loop()
        stop = asyncio.Event()
        with contextlib.ExitStack() as cleanup:
            # The serve stops the use of this wake before its loop closes.
            self._wake = partial(loop.call_soon_threadsafe, stop.set)
            cleanup.callback(setattr, self, "_wake", None)
            while not self.should_exit:
                await stop.wait()
                stop.clear()


def build_server(web_application: FastAPI, graceful_shutdown_seconds: int = 3) -> QuietServer:
    """Build the daemon's HTTP server for an already-bound socket (passed to run()).

    The HTTP test fixture uses it too, so the tests use the daemon's real
    server configuration, not a copy.

    Returns:
        The server.

    """
    return QuietServer(
        uvicorn.Config(
            web_application,
            ws=_DashboardWebSocket,
            ws_max_size=131_072,
            # Let cloudflared remove idle connections from its pool after 90 s.
            # If we close first, a POST can fail while the tunnel writes its body.
            timeout_keep_alive=120,
            # The graceful path waits for open connections, and the SSE
            # streams never close on their own — force-close after the grace.
            timeout_graceful_shutdown=graceful_shutdown_seconds,
            lifespan="on",
            access_log=False,
            log_level="warning",
        ),
    )
