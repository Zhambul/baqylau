# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the text of a failed worker call in the worker."""

from __future__ import annotations

import asyncio
import traceback

from baqylau_extension_api.runtime.codec import ModelHandler
from baqylau_extension_api.runtime.models import ExtensionTransportError

from tests.extension_api import rpc_samples

PRIVATE_TEXT = "sk-live-0123456789"


def _leaky(_request: rpc_samples.EchoRequest) -> rpc_samples.EchoRequest:
    message = f"upstream refused the call with api_key={PRIVATE_TEXT}"
    raise RuntimeError(message)


async def _host_error() -> ExtensionTransportError:
    async with rpc_samples.connected_channels() as pair:
        pair.worker.register(
            "worker.leaky", ModelHandler(rpc_samples.EchoRequest, rpc_samples.ECHO_ADAPTER, _leaky), "control",
        )
        try:
            await pair.host.call("worker.leaky", rpc_samples.EchoRequest(text="x"), rpc_samples.ECHO_ADAPTER)
        except ExtensionTransportError as error:
            return error
    message = "the call did not fail"
    raise AssertionError(message)


def test_host_error_has_no_worker_traceback() -> None:
    """The audit stores the whole exception chain, so the host error must not hold the worker's text."""
    error = asyncio.run(_host_error())

    assert PRIVATE_TEXT not in "".join(traceback.format_exception(error))
