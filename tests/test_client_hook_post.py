# Copyright (c) 2026 Zhambyl Yermagambet
"""A hook process sends its POST without http.client.

The harness waits for each hook process. `client/_daemon_post.py` sends one
HTTP/1.0 request on a socket, so the hook does not import `http.client` and
its `email` package. These tests use h11, the HTTP library of the daemon's
server (uvicorn), as the other end, so the client must agree with that server.
"""

from __future__ import annotations

import subprocess  # noqa: S404 -- Run the local hook clients to read their imports.
import sys
from http import HTTPStatus

import pytest

from tests import client_h11_server, client_loading_runtime_dependencies as runtime_dependencies, test_client_loading
from tests.client_test_servers import free_port

daemon_post = test_client_loading.load_shared("_daemon_post")
h11_server = client_h11_server.h11_server

HOOK_PATH = "/api/harnesses/claude_code/hooks"
HOOK_BODY = b'{"hook_event_name":"PreToolUse","session_id":"session-one"}'
REPLY_BODY = b'{"hookSpecificOutput":{"hookEventName":"PreToolUse"}}'
WINDOW_HEADER = "X-Baqylau-Terminal-Window"
WINDOW_ID = "77"
LOCAL_HOST = "127.0.0.1"
CLIENT_TIMEOUT_SECONDS = 15
# A client that waited for the server to close would get no reply in this time.
SHORT_TIMEOUT_SECONDS = 1.0
# The packages that made a hook process slow. A hook must not load them again.
SLOW_PACKAGES = frozenset(("http", "email", "typing", "pathlib", "urllib"))


def _post(server: client_h11_server.H11Server, window_id: str = WINDOW_ID) -> bytes | None:
    """Send the hook body to the test server.

    Returns:
        The reply of the client function.

    """
    headers = {WINDOW_HEADER: window_id}
    return daemon_post.post(HOOK_PATH, HOOK_BODY, headers, (LOCAL_HOST, server.port))


def test_post_sends_exact_bytes_and_gets_reply(h11_server: client_h11_server.H11Server) -> None:
    """The server gets the exact body and the headers, and the client gets the reply body."""
    h11_server.reply = client_h11_server.Reply(REPLY_BODY)

    assert _post(h11_server) == REPLY_BODY
    received = h11_server.requests[0]
    request_line = (received.method, received.target, received.http_version)
    assert (request_line, received.body) == ((b"POST", HOOK_PATH.encode(), b"1.0"), HOOK_BODY)
    assert received.headers["host"] == f"{LOCAL_HOST}:{h11_server.port}"
    assert received.headers["content-type"] == "application/json"
    assert received.headers[WINDOW_HEADER.lower()] == WINDOW_ID


@pytest.mark.parametrize(
    "reply",
    [
        # A reply to an HTTP/1.0 request can end when the server closes the connection.
        client_h11_server.Reply(REPLY_BODY, sized=False),
        # A sized reply ends after its Content-Length, also when the connection stays open.
        client_h11_server.Reply(REPLY_BODY, hold_open=True),
    ],
)
def test_reply_ends_at_length_or_close(
    h11_server: client_h11_server.H11Server,
    reply: client_h11_server.Reply,
) -> None:
    """The client gets the whole body before its timeout."""
    h11_server.reply = reply
    address = (LOCAL_HOST, h11_server.port)

    assert daemon_post.post(HOOK_PATH, HOOK_BODY, {}, address, SHORT_TIMEOUT_SECONDS) == REPLY_BODY


@pytest.mark.parametrize(
    "reply",
    [
        # A part of a permission decision must not go to the harness.
        client_h11_server.Reply(REPLY_BODY, cut_after=5),
        client_h11_server.Reply(b'{"detail":"Not Found"}', status=HTTPStatus.NOT_FOUND),
    ],
)
def test_incomplete_or_refused_reply_is_nothing(
    h11_server: client_h11_server.H11Server,
    reply: client_h11_server.Reply,
) -> None:
    """Only a complete HTTP 200 reply gives a reply."""
    h11_server.reply = reply

    assert _post(h11_server) is None


def test_header_with_line_break_is_not_sent(h11_server: client_h11_server.H11Server) -> None:
    """A line break in a header value cannot add a header: nothing is sent."""
    assert _post(h11_server, f"{WINDOW_ID}\r\nX-Baqylau-Account-Id: other") is None
    assert not h11_server.requests


def test_closed_port_is_nothing() -> None:
    """A daemon that does not listen gives no reply and no error."""
    assert daemon_post.post(HOOK_PATH, HOOK_BODY, {}, (LOCAL_HOST, free_port())) is None


@pytest.mark.parametrize("name", ["claude_hook.py", "codex_hook.py"])
def test_hook_does_not_import_slow_modules(name: str) -> None:
    """A hook process imports none of the modules that made it slow.

    With `http.client`, `typing` and `pathlib`, a hook took 48 ms; without them
    it takes 25 ms. The harness waits for each hook.
    """
    completed = subprocess.run(  # noqa: S603 -- A fixed local client, without a shell.
        [sys.executable, "-I", "-S", "-X", "importtime", runtime_dependencies.clients.path(name)],
        input=b"{}",
        capture_output=True,
        env={"BAQYLAU_DASHBOARD_PORT": str(free_port())},
        timeout=CLIENT_TIMEOUT_SECONDS,
        check=False,
    )
    import_lines = completed.stderr.decode().splitlines()
    imported = {line.rpartition("|")[2].strip() for line in import_lines}
    slow = {module for module in imported if module.split(".")[0] in SLOW_PACKAGES}
    assert completed.returncode == 0
    assert "_daemon_post" in imported
    assert not slow
