# Copyright (c) 2026 Zhambyl Yermagambet
"""Wait for a daemon that starts and refuses connections for a short time."""

from __future__ import annotations

import socket
from contextlib import closing

import pytest

from sdk.client_application import ApplicationResource
from sdk.client_wait import WaitTimeoutError
from sdk.transport import HttpTransport

LOCAL_HOST = "127.0.0.1"
WAIT_SECONDS = 0.3


def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind((LOCAL_HOST, 0))
        return int(probe.getsockname()[1])


def test_ready_wait_goes_on_while_port_refuses() -> None:
    """A refused connection is a daemon that is not ready yet, so the wait goes on until its timeout."""
    transport = HttpTransport(f"http://{LOCAL_HOST}:{_closed_port()}", timeout=WAIT_SECONDS)
    with closing(transport), pytest.raises(WaitTimeoutError):
        ApplicationResource(transport).wait_until_ready(timeout=WAIT_SECONDS)
