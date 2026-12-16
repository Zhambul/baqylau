# Copyright (c) 2026 Zhambyl Yermagambet
"""Read application snapshots independently of session data and keep the stream alive."""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

from api import sse
from api.application.mapper import preferences as application_mapper

if TYPE_CHECKING:
    from api.sessiondata import stream_session_models as session_models
    from dashboard.services.workspace_models import SessionApplicationSnapshot
    from domain.ids import SessionId

APPLICATION_EVENT = "application"
APPLICATION_POLL_SECONDS = 1.0


async def wait_frame(
    changed: asyncio.Event,
    application: asyncio.Task[str] | None,
    state: session_models.SessionFrameState,
) -> str | None:
    """Wait for a session change, a completed application read, or a heartbeat.

    Returns:
        A heartbeat when due. The stream loop handles the other events.

    """
    if changed.is_set() or state.more_to_read or (application is not None and application.done()):
        return None
    loop = asyncio.get_running_loop()
    timeout = sse.heartbeat_wait(state.heartbeat_at, loop.time())
    notice = asyncio.create_task(changed.wait())
    try:
        readers = (notice,) if application is None else (notice, application)
        done, _pending = await asyncio.wait(readers, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        if done:
            return None
        state.heartbeat_at = loop.time()
        return sse.BEAT
    finally:
        notice.cancel()
        await asyncio.gather(notice, return_exceptions=True)


async def next_application_frame(
    service: session_models.SessionSnapshotReader,
    session_id: SessionId,
    state: session_models.SessionFrameState,
    workspace: asyncio.Event | None = None,
) -> str:
    """Read drafts and queued messages on change. Check the terminal on a timer.

    Returns:
        The initial application frame or the next changed frame.

    """
    changed = workspace if workspace is not None else asyncio.Event()
    while True:
        if state.application is not None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(changed.wait(), APPLICATION_POLL_SECONDS)
        changed.clear()
        application = await read_application(service, session_id, state)
        if application != state.application:
            state.application = application
            return sse.sse_frame(APPLICATION_EVENT, application_mapper.session_application(application))


async def read_application(
    service: session_models.SessionSnapshotReader,
    session_id: SessionId,
    state: session_models.SessionFrameState,
) -> SessionApplicationSnapshot:
    """Read the application state of the session.

    The stored parts change only by a store commit, and each commit sends a
    notice. So while no notice came after the last read, the read keeps them
    and reads only the terminal and the errors.

    Returns:
        The application state.

    """
    notices = None if state.changes is None else state.changes.notices
    unchanged = state.application if notices is not None and notices == state.application_notices else None
    application = await sse.off_loop(service.snapshot, session_id, unchanged)
    state.application_notices = notices
    return application
