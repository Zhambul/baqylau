# Copyright (c) 2026 Zhambyl Yermagambet
"""Send a model request to its provider, with the headers of the harness.

The request headers, with the sign-in, are only sent on. They are not stored.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from collections.abc import Mapping

    from starlette.requests import Request

# The cache asks for plain replies, so that it can store them.
DROPPED_REQUEST_HEADERS = frozenset(("host", "content-length", "connection", "accept-encoding"))
DROPPED_REPLY_HEADERS = frozenset((
    "content-length", "transfer-encoding", "connection", "content-encoding", "set-cookie", "date",
))
REPLY_SECONDS = 600
CONNECT_SECONDS = 30
TIMEOUT = httpx.Timeout(REPLY_SECONDS, connect=CONNECT_SECONDS)
STREAM_TYPE = "text/event-stream"
STREAM_END = b"event: message_stop"


class Upstream:
    """Send model requests to the providers."""

    def __init__(self, addresses: Mapping[str, str], transport: httpx.AsyncBaseTransport | None = None) -> None:
        """Use the address of each provider."""
        self.addresses = addresses
        self.client = httpx.AsyncClient(timeout=TIMEOUT, transport=transport)

    async def send(self, request: Request, body: bytes) -> httpx.Response:
        """Send one request to its provider.

        Returns:
            The reply of the provider, before its body.

        """
        address = self.addresses[str(request.path_params["provider"])]
        path = str(request.path_params["path"])
        url = httpx.URL(f"{address}/{path}", query=request.url.query.encode())
        headers = _sent_headers(request)
        sent = self.client.build_request(request.method, url, headers=headers, content=body)
        return await self.client.send(sent, stream=True)


def reply_headers(reply: httpx.Response) -> dict[str, str]:
    """Return the reply headers that the harness gets.

    Returns:
        The headers with no length, encoding or cookie of the provider.

    """
    return {name: header for name, header in reply.headers.items() if name not in DROPPED_REPLY_HEADERS}


def complete(reply: bytes, content_type: str) -> bool:
    """Tell whether the provider sent all of a reply.

    Returns:
        True for a stream that ended, and for a JSON document.

    """
    if content_type.startswith(STREAM_TYPE):
        return STREAM_END in reply
    try:
        json.loads(reply)
    except ValueError:
        return False
    return True


def _sent_headers(request: Request) -> dict[str, str]:
    headers = dict(request.headers)
    for name in DROPPED_REQUEST_HEADERS:
        headers.pop(name, None)
    headers["accept-encoding"] = "identity"
    return headers
