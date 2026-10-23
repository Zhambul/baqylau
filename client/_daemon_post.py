# Copyright (c) 2026 Zhambyl Yermagambet
# client/_daemon_post.py — one POST to the daemon, for a process that sends one request.
#
# The harness starts a hook process for each hook event and waits for it, two
# times for each tool call. `http.client` was the largest part of that time:
# its import loads the `email` package to parse the reply headers. Measured with
# real hook payloads against a daemon, a hook took 48 ms with `http.client` and
# 25 ms with this module (Python itself takes 15 ms). Thus this module sends one
# HTTP/1.0 request on a socket. HTTP/1.0 has no chunked body, so the reply is a
# status line, headers, and a body of Content-Length bytes, or, with no
# Content-Length, a body that ends when the daemon closes the connection. The
# clients that stay open, such as the panes, read with `http.client`
# (`_daemon_exchange.py`).
#
# For the same reason, this module imports only `socket` and `_http`: `typing`
# and `pathlib` each added about 4 ms to a hook process. The daemon listens on
# IPv4 127.0.0.1, so the socket connects to it with no name lookup.
#
# A failure never leaves this module: the reply is None, as in `_daemon.py`.
from __future__ import annotations

import socket
from itertools import starmap

import _http

# The flag of `typing`, without the import of `typing`.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping
    from io import BufferedReader

# Hooks are local, but a busy workstation can briefly deschedule both the
# harness client and its daemon while many sessions start together. Keep the
# bound finite without dropping canonical events during that startup burst.
TIMEOUT_SECONDS = 5.0
LINE_END = b"\r\n"
HEADER_ENCODING = "latin-1"
STATUS_OK = b"200"
CONTENT_LENGTH = b"content-length"
# A line break in a header would start a new header, as http.client also refuses.
LINE_BREAKS = frozenset("\r\n")


def post(
    path: str,
    body: bytes,
    headers: Mapping[str, str] | None = None,
    address: tuple[str, int] = ("", 0),
    timeout: float = TIMEOUT_SECONDS,
) -> bytes | None:
    """POST exact bytes to the daemon.

    An empty host or a zero port selects the address of `_http.py`.

    Returns:
        The reply body on HTTP 200, else None, which every caller reads as
        "nothing happened".

    """
    host, port = address
    daemon_address = (host or _http.HOST, port or _http.PORT)
    try:
        return _exchange(path, body, headers, daemon_address, timeout)
    except (OSError, ValueError):  # A UnicodeError is a ValueError.
        return None


def _exchange(
    path: str,
    body: bytes,
    headers: Mapping[str, str] | None,
    address: tuple[str, int],
    timeout: float,
) -> bytes | None:
    """Send one request and read its reply.

    Returns:
        The reply body on HTTP 200, else None.

    """
    request = _request(path, body, headers, address)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout)
        connection.connect(address)
        connection.sendall(request)
        with connection.makefile("rb") as reply:
            return _ok_body(reply)


def _request(
    path: str,
    body: bytes,
    headers: Mapping[str, str] | None,
    address: tuple[str, int],
) -> bytes:
    """Encode one HTTP/1.0 request with the headers that http.client also sends.

    Returns:
        The request head and body.

    """
    sent_headers = {
        "Host": f"{address[0]}:{address[1]}",
        "Accept-Encoding": "identity",
        "Content-Type": "application/json",
        **(headers or {}),
        "Content-Length": str(len(body)),
    }
    lines = [f"POST {path} HTTP/1.0", *starmap(_header_line, sent_headers.items())]
    head = LINE_END.join(line.encode(HEADER_ENCODING) for line in lines)
    return head + LINE_END + LINE_END + body


def _header_line(name: str, header_value: str) -> str:
    """Return one header line.

    Returns:
        The line without its line end.

    Raises:
        ValueError: If the header has a line break.

    """
    if LINE_BREAKS.intersection(name + header_value):
        message = f"line break in header {name!r}"
        raise ValueError(message)
    return f"{name}: {header_value}"


def _ok_body(reply: BufferedReader) -> bytes | None:
    """Read the body of an HTTP 200 reply.

    Returns:
        The body, or None for another status, or for a reply that stopped
        before its Content-Length.

    """
    # For example `HTTP/1.1 200 OK`.
    if reply.readline().split()[1:2] != [STATUS_OK]:
        return None
    content_length = _content_length(reply)
    if content_length is None:
        return reply.read()
    body = reply.read(content_length)
    return body if len(body) == content_length else None


def _content_length(reply: BufferedReader) -> int | None:
    """Read the header lines of a reply, to the empty line after them.

    Returns:
        The Content-Length, or None when the reply has no such header.

    Raises:
        ValueError: If the reply stops before the empty line.

    """
    content_length = None
    header_line = reply.readline()
    while header_line.strip():
        name, _, header_value = header_line.partition(b":")
        if name.strip().lower() == CONTENT_LENGTH:
            content_length = int(header_value)
        header_line = reply.readline()
    if not header_line:
        message = "the reply stopped in its headers"
        raise ValueError(message)
    return content_length
