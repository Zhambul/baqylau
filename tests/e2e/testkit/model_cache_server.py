# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the model cache of one test worker on a local port, in a thread of the worker."""

from __future__ import annotations

import socket
import threading
from typing import TYPE_CHECKING

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route

if TYPE_CHECKING:
    from tests.e2e.testkit.model_cache import ModelCache

LOCAL_HOST = "127.0.0.1"
STOP_SECONDS = 5
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def application(cache: ModelCache) -> Starlette:
    """Route each request to a provider address through the cache.

    Returns:
        The web application of the cache.

    """
    return Starlette(routes=[Route("/{provider}/{path:path}", cache.answer, methods=list(METHODS))])


class RunningCache:
    """Run a model cache until the worker stops it."""

    def __init__(self, cache: ModelCache) -> None:
        """Bind a free local port and start to answer on it."""
        self.cache = cache
        # The port listens from here on, so a request waits until the server takes it.
        bound = socket.create_server((LOCAL_HOST, 0))
        self.port = int(bound.getsockname()[1])
        config = uvicorn.Config(application(cache), log_level="warning", lifespan="off")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [bound]}, name="e2e-model-cache", daemon=True,
        )
        self._thread.start()

    def url(self, provider: str) -> str:
        """Return the address that takes the place of one provider.

        Returns:
            The local address of the provider.

        """
        return f"http://{LOCAL_HOST}:{self.port}/{provider}"

    def stop(self) -> None:
        """Stop the server."""
        self._server.should_exit = True
        self._thread.join(STOP_SECONDS)
