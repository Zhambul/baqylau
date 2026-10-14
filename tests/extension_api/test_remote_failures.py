# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the text of a failed worker call in the worker."""

from __future__ import annotations

import asyncio
import traceback
from typing import TYPE_CHECKING

from baqylau_extension_api.models.base import NonemptyText, WireModel
from baqylau_extension_api.runtime.codec import ModelHandler
from baqylau_extension_api.runtime.models import ExtensionTransportError
from pydantic import TypeAdapter

from tests.extension_api import rpc_samples

if TYPE_CHECKING:
    from baqylau_extension_api.runtime.contract import EncodedHandler

PRIVATE_TEXT = "sk-live-0123456789"


class OtherReply(WireModel):
    """A reply of another SDK version: it has a field that the host model does not know."""

    text: NonemptyText
    token: NonemptyText


def _leaky(_request: rpc_samples.EchoRequest) -> rpc_samples.EchoRequest:
    message = f"upstream refused the call with api_key={PRIVATE_TEXT}"
    raise RuntimeError(message)


def _other_reply(request: rpc_samples.EchoRequest) -> OtherReply:
    return OtherReply(text=request.text, token=PRIVATE_TEXT)


async def _host_error(capability: EncodedHandler) -> ExtensionTransportError:
    async with rpc_samples.connected_channels() as pair:
        pair.worker.register("worker.leaky", capability, "control")
        try:
            await pair.host.call("worker.leaky", rpc_samples.EchoRequest(text="x"), rpc_samples.ECHO_ADAPTER)
        except ExtensionTransportError as error:
            return error
    message = "the call did not fail"
    raise AssertionError(message)


def test_host_error_has_no_worker_traceback() -> None:
    """The audit stores the whole exception chain, so the host error must not hold the worker's text."""
    error = asyncio.run(_host_error(ModelHandler(rpc_samples.EchoRequest, rpc_samples.ECHO_ADAPTER, _leaky)))

    assert PRIVATE_TEXT not in "".join(traceback.format_exception(error))


def test_host_error_has_no_reply_data() -> None:
    """A reply that does not match the host model must not put the reply data into the exception chain."""
    other = ModelHandler(rpc_samples.EchoRequest, TypeAdapter(OtherReply), _other_reply)

    error = asyncio.run(_host_error(other))

    assert "does not match its public model" in str(error)
    assert PRIVATE_TEXT not in "".join(traceback.format_exception(error))
