# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that the HTTP server does not wake while the daemon is idle."""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import threading
import time
from email.utils import parsedate_to_datetime
from http.client import HTTPConnection
from typing import TYPE_CHECKING

from fastapi import FastAPI

from api.quiet_server import build_server
from tests import quiet_server_support as support

if TYPE_CHECKING:
    from api.quiet_server import QuietServer

IDLE_SECONDS = 0.5
# Uvicorn's own main loop waits about ten times in this idle time.
MOST_IDLE_WAITS = 1
# A date header has a resolution of one second.
MOST_DATE_ERROR_SECONDS = 2
TUNNEL_IDLE_SECONDS = 90


def test_the_tunnel_retires_idle_connections_first() -> None:
    """Keep the connection open while the tunnel can use it for a session close."""
    assert build_server(FastAPI()).config.timeout_keep_alive > TUNNEL_IDLE_SECONDS


def test_an_idle_server_does_not_wake() -> None:
    """The event loop waits with no timer until something comes."""
    selector = support.CountingSelector()
    with support.served(support.server(), selector):
        before = selector.waits
        time.sleep(IDLE_SECONDS)
        assert selector.waits - before <= MOST_IDLE_WAITS


def test_a_stop_request_ends_the_serve() -> None:
    """A stop request from another thread wakes the loop: no timer looks for it."""
    quiet_server = support.server()
    with support.served(quiet_server, support.CountingSelector()):
        assert not quiet_server.should_exit
    assert quiet_server.should_exit


def test_a_response_has_a_current_date() -> None:
    """A response made after an idle time has the date of its own second and the server header."""
    with support.served(support.server(), support.CountingSelector()) as port:
        connection = HTTPConnection("127.0.0.1", port, timeout=support.STOP_TIMEOUT_SECONDS)
        with contextlib.closing(connection):
            connection.request("GET", "/")
            response = connection.getresponse()
            response.read()
    sent_at = parsedate_to_datetime(str(response.getheader("date"))).timestamp()
    assert abs(sent_at - time.time()) <= MOST_DATE_ERROR_SECONDS
    assert response.getheader("server") == "uvicorn"


def test_a_signal_stops_a_main_thread_server() -> None:
    """A signal from another thread wakes the main thread's wait, and its handler stops the server."""
    previous = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    quiet_server = support.server()
    bound = socket.create_server(("127.0.0.1", 0))
    sender = threading.Thread(target=_send_stop_signal, args=(quiet_server,))
    sender.start()
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(signal.signal, signal.SIGTERM, previous)
        cleanup.callback(bound.close)
        cleanup.callback(sender.join, support.STOP_TIMEOUT_SECONDS)
        quiet_server.run(sockets=[bound])
    assert quiet_server.should_exit


def _send_stop_signal(quiet_server: QuietServer) -> None:
    support.wait_until_started(quiet_server)
    os.kill(os.getpid(), signal.SIGTERM)
