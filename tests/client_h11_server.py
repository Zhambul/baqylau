# Copyright (c) 2026 Zhambyl Yermagambet
"""Run a test HTTP server with h11, the HTTP library of the daemon's server (uvicorn)."""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import TYPE_CHECKING

import h11
import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

READ_BYTES = 65536
SERVER_TIMEOUT_SECONDS = 5


@dataclass
class Reply:
    """Tell the test server what to answer."""

    body: bytes
    status: int = HTTPStatus.OK
    # False: the reply has no Content-Length, so it ends when the server closes.
    sized: bool = True
    # Close the connection after this number of body bytes; None sends all of them.
    cut_after: int | None = None
    # Keep the connection open after the reply, until the test ends.
    hold_open: bool = False


@dataclass
class Received:
    """Contain one request that the server received."""

    method: bytes
    target: bytes
    http_version: bytes
    headers: dict[str, str]
    body: bytes


@dataclass
class H11Server:
    """Record the requests that the test server received."""

    port: int
    reply: Reply = field(default_factory=lambda: Reply(b"{}"))
    requests: list[Received] = field(default_factory=list)
    test_ended: threading.Event = field(default_factory=threading.Event)


def _receive(connection: h11.Connection, peer: socket.socket) -> Received:
    """Read one complete request.

    Returns:
        The request.

    """
    events: list[h11.Event] = []
    while not events or not isinstance(events[-1], h11.EndOfMessage):
        event = connection.next_event()
        if event is h11.NEED_DATA:
            connection.receive_data(peer.recv(READ_BYTES))
        elif isinstance(event, h11.Event):
            events.append(event)
    request = events[0]
    assert isinstance(request, h11.Request)
    return Received(
        method=request.method,
        target=request.target,
        http_version=request.http_version,
        headers={name.decode(): header_value.decode() for name, header_value in request.headers},
        body=b"".join(event.data for event in events if isinstance(event, h11.Data)),
    )


def _answer(connection: h11.Connection, peer: socket.socket, reply: Reply) -> None:
    """Send the reply that the test asks for."""
    headers = [("Content-Type", "application/json")]
    if reply.sized:
        headers.append(("Content-Length", str(len(reply.body))))
    response = h11.Response(status_code=reply.status, headers=headers)
    peer.sendall(connection.send(response) or b"")
    # A slice to None is the whole body.
    body = h11.Data(data=reply.body[: reply.cut_after])
    peer.sendall(connection.send(body) or b"")
    if reply.cut_after is None:
        peer.sendall(connection.send(h11.EndOfMessage()) or b"")


def _serve(listener: socket.socket, server: H11Server) -> None:
    """Answer each connection until the listener closes."""
    while True:
        try:
            peer, _ = listener.accept()
        except OSError:
            return
        with peer:
            peer.settimeout(SERVER_TIMEOUT_SECONDS)
            connection = h11.Connection(our_role=h11.SERVER)
            server.requests.append(_receive(connection, peer))
            _answer(connection, peer, server.reply)
            if server.reply.hold_open:
                server.test_ended.wait(SERVER_TIMEOUT_SECONDS)


@pytest.fixture
def h11_server() -> Iterator[H11Server]:
    """Run an h11 server on a free local port until the test ends.

    Yields:
        The record of the server.

    """
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    server = H11Server(port=listener.getsockname()[1])
    thread = threading.Thread(target=_serve, args=(listener, server), daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.test_ended.set()
        listener.close()
    thread.join(timeout=SERVER_TIMEOUT_SECONDS)
