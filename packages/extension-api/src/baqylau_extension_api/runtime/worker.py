# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the installed SDK worker on an inherited local socket."""

import argparse
import asyncio
import os
import socket
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from baqylau_extension_api.manifest.processes import MAX_PROCESS_SECONDS
from baqylau_extension_api.runtime import bootstrap, methods
from baqylau_extension_api.runtime.channel import RpcChannel, stream_channel
from baqylau_extension_api.runtime.models import MAX_HEADER_BYTES

REQUEST_SECONDS = 30.0
# The channel bounds the longest call: a host program call. Each bridge bounds its own class of call.
CHANNEL_SECONDS = REQUEST_SECONDS + MAX_PROCESS_SECONDS


class WorkerArguments(argparse.Namespace):
    """Hold the host-owned socket, revision, and checked package directory."""

    rpc_fd: int
    runtime_revision: str
    package_directory: Path


def main() -> None:
    """Start an isolated worker; stdout and stderr never carry RPC frames.

    The worker ends when its host connection ends. A call that still runs then
    has no one to take its result, and its thread would keep the process alive
    without a host, so the process ends without a wait for it.
    """
    parser = argparse.ArgumentParser(description="Run one Baqylau extension worker.")
    parser.add_argument("--rpc-fd", type=int, required=True)
    parser.add_argument("--runtime-revision", required=True)
    parser.add_argument("--package-directory", type=Path, required=True)
    arguments = WorkerArguments()
    parser.parse_args(namespace=arguments)
    asyncio.run(_serve(arguments))
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


async def _serve(arguments: WorkerArguments) -> None:
    async with _worker_channel(arguments) as channel:
        channel.register_async(methods.LOAD, bootstrap.WorkerBootstrap(
            channel, REQUEST_SECONDS, arguments.runtime_revision, arguments.package_directory,
        ))
        channel.start()
        await channel.completion


@asynccontextmanager
async def _worker_channel(arguments: WorkerArguments) -> AsyncIterator[RpcChannel]:
    with socket.socket(fileno=arguments.rpc_fd) as inherited:
        streams = await asyncio.open_connection(sock=inherited, limit=MAX_HEADER_BYTES)
        channel = stream_channel(*streams, arguments.runtime_revision, CHANNEL_SECONDS)
        try:
            yield channel
        finally:
            await channel.close()


if __name__ == "__main__":
    main()
