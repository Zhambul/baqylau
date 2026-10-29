# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer the model requests of one test worker with stored replies of the same harness version.

A request that the store has for this harness version gets the stored reply at
once. Another request goes to the provider, and a complete reply is stored.
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import TYPE_CHECKING, NamedTuple

import httpx
from starlette.responses import Response, StreamingResponse

from tests.e2e.testkit import model_replies, model_requests, model_store, model_upstream

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from starlette.requests import Request

MESSAGES_ROUTE = ("POST", "v1/messages")
# The name and the version at the start of the user agent, for example
# `claude-cli/2.1.312 (external, cli)`, name the directory of the replies. A
# request with no version is not stored.
HARNESS_VERSION = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*/\d+\.\d+\.\d+[0-9A-Za-z.+-]*")
SUCCESS = 200


class CachedRequest(NamedTuple):
    """Contain one model request that the cache can answer, and the file of its reply."""

    entry: Path
    keyed: model_requests.KeyedRequest


class ModelCache:
    """Answer the model requests of one test worker, one test at a time."""

    def __init__(self, directory: Path, upstream: model_upstream.Upstream, log: Path | None = None) -> None:
        """Send each request to its provider until a test starts."""
        self.directory = directory
        self.upstream = upstream
        self.log = log
        self._lock = threading.Lock()
        self._test = ""
        self._caching = False
        self._used: list[Path] = []

    def begin(self, test: str) -> None:
        """Start a test."""
        with self._lock:
            self._test = test
            self._caching = True
            self._used = []

    def fail(self) -> None:
        """Forget the replies that the failed test used, and send its later requests to the provider."""
        with self._lock:
            used = self._used
            self._used = []
            self._caching = False
        model_store.forget(used)

    async def answer(self, request: Request) -> Response:
        """Answer one request with a stored reply, or with the reply of the provider.

        Returns:
            The stored reply, or the reply of the provider as it comes.

        """
        began = time.monotonic()
        body = await request.body()
        cached = self._cached_request(request, body)
        stored = None if cached is None else model_store.read(cached.entry)
        if cached is not None and stored is not None:
            self._write_log(request, "cache", began)
            return Response(_filled(cached, stored), media_type=stored.content_type)
        reply = await self.upstream.send(request, body)
        return StreamingResponse(
            self._relay(reply, cached, request, began),
            status_code=reply.status_code,
            headers=model_upstream.reply_headers(reply),
        )

    def _cached_request(self, request: Request, body: bytes) -> CachedRequest | None:
        harness = HARNESS_VERSION.match(request.headers.get("user-agent", ""))
        route = (request.method, request.path_params["path"])
        if harness is None or route != MESSAGES_ROUTE:
            return None
        try:
            keyed = model_requests.keyed_request(harness.group(0), body)
        except (TypeError, ValueError):
            return None
        entry = model_store.entry_path(self.directory, harness.group(0), keyed.key)
        with self._lock:
            if not self._caching:
                return None
            self._used.append(entry)
        return CachedRequest(entry, keyed)

    async def _relay(
        self, reply: httpx.Response, cached: CachedRequest | None, request: Request, began: float,
    ) -> AsyncIterator[bytes]:
        chunks: list[bytes] = []
        try:
            async for chunk in reply.aiter_bytes():
                chunks.append(chunk)
                yield chunk
        except httpx.HTTPError:
            # The harness sees a reply with no end, as it would without the cache.
            return
        finally:
            await reply.aclose()
        self._write_log(request, "model", began)
        with self._lock:
            kept = self._caching and reply.status_code == SUCCESS
        if kept and cached is not None:
            _keep(cached, reply.headers.get("content-type", ""), b"".join(chunks))

    def _write_log(self, request: Request, answer: str, began: float) -> None:
        if self.log is None:
            return
        fields = {
            "test": self._test,
            "path": request.url.path,
            "answer": answer,
            "seconds": round(time.monotonic() - began, 3),
        }
        with self.log.open("a", encoding="utf-8") as log_file:
            log_file.write(f"{json.dumps(fields)}\n")


def _filled(cached: CachedRequest, stored: model_store.StoredReply) -> bytes:
    return model_replies.filled_reply(stored.template, cached.keyed.run_values)


def _keep(cached: CachedRequest, content_type: str, reply: bytes) -> None:
    if model_upstream.complete(reply, content_type):
        template = model_replies.reply_template(reply, cached.keyed.run_values)
        model_store.write(cached.entry, model_store.StoredReply(content_type, template))
