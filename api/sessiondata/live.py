# Copyright (c) 2026 Zhambyl Yermagambet
"""Share one read-only WebSocket among a tab's live views."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing, suppress
from dataclasses import dataclass

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from api.extensions.change_frames import change_frames
from api.extensions.change_models import ExtensionChangeQuery
from api.extensions.change_routes import Stream
from api.extensions.change_stream import ChangeStream
from api.sessiondata.models import subscription
from api.sessiondata.stream_global_frames import global_frames
from api.sessiondata.stream_global_models import GlobalFrameSources
from api.sessiondata.stream_routes import GlobalStreamDependency, SessionStreamDependency
from api.sessiondata.stream_session_frames import session_frames
from api.sessiondata.stream_session_models import SessionStreamPosition, SessionStreamServices
from domain.ids import SessionId

router = APIRouter()
MAX_READERS = 64
MAX_COMMAND_LENGTH = 32_768


@dataclass(frozen=True)
class Sources:
    """Use the same sources and event format as the HTTP streams."""

    overview: GlobalFrameSources
    sessions: SessionStreamServices
    extensions: ChangeStream

    def frames(self, watch: subscription.Watch) -> AsyncGenerator[str]:
        """Select the existing reader for a validated subscription.

        Returns:
            The reader, which the sender must close.

        """
        if isinstance(watch, subscription.GlobalSubscription):
            return global_frames(self.overview, watch.cursor, watch.view_revision)
        if isinstance(watch, subscription.SessionSubscription):
            position = SessionStreamPosition(
                watch.cursor, watch.view_revision, watch.after_entry, reset_on_backlog=watch.reset_on_backlog,
            )
            return session_frames(self.sessions, SessionId(watch.session_id), position)
        query = ExtensionChangeQuery(scope=watch.scope.model_dump_json())
        return change_frames(self.extensions, watch.extension_id, watch.scope, query)


async def _forward(
    socket: WebSocket, lock: asyncio.Lock, sources: Sources, watch: subscription.Watch,
) -> None:
    # Each message has a subscription ID on line one and one complete event.
    # A slow reader cannot build an unbounded queue of frames in the server.
    async with aclosing(sources.frames(watch)) as frames:
        async for frame in frames:
            async with lock:
                await socket.send_text(f"{watch.id}\n{frame}")


async def _serve(socket: WebSocket, sources: Sources) -> None:
    lock = asyncio.Lock()
    readers: dict[int, asyncio.Task[None]] = {}
    async with asyncio.TaskGroup() as group:
        try:
            while True:
                message = await socket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                text = message.get("text")
                if not isinstance(text, str) or len(text) > MAX_COMMAND_LENGTH:
                    await socket.close(code=1008)
                    return
                try:
                    command = subscription.COMMAND.validate_json(text)
                except ValidationError:
                    await socket.close(code=1008)
                    return
                if isinstance(command, subscription.Unsubscribe):
                    reader = readers.pop(command.id, None)
                    if reader is not None:
                        reader.cancel()
                        await asyncio.gather(reader, return_exceptions=True)
                elif command.id in readers or len(readers) >= MAX_READERS:
                    await socket.close(code=1008)
                    return
                else:
                    readers[command.id] = group.create_task(_forward(socket, lock, sources, command))
        finally:
            for task in readers.values():
                task.cancel()


@router.websocket("/api/live")
async def dashboard_live(
    socket: WebSocket, overview: GlobalStreamDependency, sessions: SessionStreamDependency, extensions: Stream,
) -> None:
    """Accept subscriptions only from a page on the dashboard origin."""
    host = socket.headers.get("host")
    scheme = "https" if socket.url.scheme == "wss" else "http"
    if not host or socket.headers.getlist("origin") != [f"{scheme}://{host}"]:
        await socket.close(code=1008)
        return
    await socket.accept()
    with suppress(WebSocketDisconnect):
        await _serve(socket, Sources(overview, sessions, extensions))
