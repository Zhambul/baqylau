# Copyright (c) 2026 Zhambyl Yermagambet
# client/_daemon.py — the whole transport, shared by every client here.
#
# A POST goes through `_daemon_post.py`, which does not import `http.client`,
# because a hook process lives for one POST and the harness waits for it. The
# reads use `http.client`, not `urllib.request`: a read from a fixed local port
# needs nothing that urllib adds. For the same reason this module does not
# import `dataclasses`: with `inspect`, it added about 8 ms of CPU to each
# client process.
#
# A failure never leaves this module. A client that cannot reach the daemon does
# NOTHING — no debug row, no fallback store, no retry — because it must never
# fail the harness or the terminal that launched it, and because the daemon is
# the one interpreter: a delivery it never accepted did not happen. The single
# exception is `lines()`, whose caller reconnects for a living.
from __future__ import annotations

from http import HTTPStatus, client as http_client
from typing import TYPE_CHECKING, NamedTuple, Protocol

import _daemon_post
from _daemon_exchange import connection, get_exchange, stream_lines

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

TIMEOUT_SECONDS = _daemon_post.TIMEOUT_SECONDS


class ConnectionOptions(NamedTuple):
    """Define the daemon connection for one request."""

    host: str = ""
    port: int = 0
    timeout: float = TIMEOUT_SECONDS


DEFAULT_CONNECTION_OPTIONS = ConnectionOptions()


class JsonDocument(Protocol):
    def json_bytes(self) -> bytes: ...


def post(
    path: str,
    body: bytes,
    headers: Mapping[str, str] | None = None,
    options: ConnectionOptions = DEFAULT_CONNECTION_OPTIONS,
) -> bytes | None:
    """Post.

    POST exact bytes. The reply bytes on 200, else None — which every caller
        treats as "nothing happened".

    Returns:
        Byte data.

    """
    return _daemon_post.post(path, body, headers, (options.host, options.port), options.timeout)


def post_json(
    path: str,
    document: JsonDocument,
    options: ConnectionOptions = DEFAULT_CONNECTION_OPTIONS,
) -> bytes | None:
    return post(
        path,
        document.json_bytes(),
        options=options,
    )


def get(
    path: str,
    host: str = "",
    port: int = 0,
    timeout: float = TIMEOUT_SECONDS,
) -> bytes | None:
    """GET one resource. Its bytes on 200, else None.

    Returns:
        Byte data.

    """
    active_connection = connection(host, port, timeout)
    try:
        response_status, payload = get_exchange(active_connection, path)
    except (OSError, http_client.HTTPException, UnicodeError):
        return None
    else:
        return payload if response_status == HTTPStatus.OK else None
    finally:
        active_connection.close()


def lines(path: str, host: str, port: int, timeout: float) -> Iterator[str]:
    """Return the lines.

    The decoded lines of one streaming GET.

        Raises OSError to its caller: a stream client's reconnect loop is the one
        place a failure is not silence, because reconnecting IS its job.

    Yields:
        Decoded response lines.

    Raises:
        OSError: If an operating system operation fails.

    """
    active_connection = connection(host, port, timeout)
    try:
        yield from stream_lines(active_connection, path)
    except http_client.HTTPException as error:
        raise OSError(str(error)) from error
    finally:
        active_connection.close()
