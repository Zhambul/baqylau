# Copyright (c) 2026 Zhambyl Yermagambet
"""Read application snapshots and send heartbeats while session data is idle."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from api import sse
from api.application.mapper import preferences as application_mapper
from api.sessiondata import stream_session_models as session_models

if TYPE_CHECKING:
    from core.change_signal import ChangeSignal
    from dashboard.services.workspace_models import SessionApplicationSnapshot
    from domain.ids import SessionId

APPLICATION_EVENT = "application"
APPLICATION_POLL_SECONDS = 1.0


async def wait_frame(
    changed: asyncio.Event,
    service: session_models.SessionSnapshotReader | None,
    session_id: SessionId,
    state: session_models.SessionFrameState,
) -> str | None:
    """Wait for a change notice or a scheduled application read.

    Returns:
        An application frame or heartbeat, or None when neither is needed.

    """
    if changed.is_set():
        # A present notice wins: the data loop reads it, and it sends a due heartbeat too.
        return None
    timeout = sse.heartbeat_wait(state.heartbeat_at, asyncio.get_running_loop().time())
    if service is not None:
        timeout = min(timeout, APPLICATION_POLL_SECONDS)
    try:
        await asyncio.wait_for(changed.wait(), timeout)
    except TimeoutError:
        return await timeout_frame(service, session_id, state)
    return None


async def timeout_frame(
    service: session_models.SessionSnapshotReader | None,
    session_id: SessionId,
    state: session_models.SessionFrameState,
) -> str | None:
    """Read due application data and keep the stream connection active.

    Returns:
        A changed application frame, a due heartbeat, or None.

    """
    now = asyncio.get_running_loop().time()
    application = await session_application_frame(service, session_id, state, now)
    if application[1] is not None:
        return application[1]
    if now - state.heartbeat_at >= sse.STREAM_HEARTBEAT_SECONDS:
        state.heartbeat_at = now
        return sse.BEAT
    return None


async def session_application_frame(
    service: session_models.SessionSnapshotReader | None,
    session_id: SessionId,
    state: session_models.SessionFrameState,
    now: float,
) -> tuple[bool, str | None]:
    """Read and build a changed session application frame when it is due.

    Returns:
        Whether a snapshot was read, and its frame if the snapshot changed.

    """
    due = service is not None and now - state.application_read_at >= APPLICATION_POLL_SECONDS
    if not due or service is None:
        return False, None
    next_application = await read_application(service, session_id, state)
    state.application_read_at = now
    if next_application == state.application:
        return True, None
    state.application = next_application
    state.heartbeat_at = now
    return True, sse.sse_frame(APPLICATION_EVENT, application_mapper.session_application(state.application))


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


async def initial_session_state(
    service: session_models.SessionSnapshotReader | None,
    session_id: SessionId,
    cursor: int,
    change_signal: ChangeSignal | None = None,
) -> session_models.SessionFrameState:
    """Read the state that a new session stream needs.

    Returns:
        The initial cursor, optional application snapshot, and read times.

    """
    state = session_models.SessionFrameState(cursor, None, 0, 0, changes=change_signal)
    if service is not None:
        state.application = await read_application(service, session_id, state)
    now = asyncio.get_running_loop().time()
    state.heartbeat_at = now
    state.application_read_at = now
    return state
