# Copyright (c) 2026 Zhambyl Yermagambet
"""Produce server-sent event frames for one session."""

from __future__ import annotations

import asyncio
from contextlib import aclosing
from typing import TYPE_CHECKING

from api import sse
from api.sessiondata import (
    mapper,
    stream_session_contract,
    stream_session_models as session_models,
    stream_session_updates as application_updates,
)
from core.change_signal import ChangeSignal, session_changes

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain.ids import SessionId
    from repository.contract.session_data import SessionDelta

RESET_EVENT = "reset"
BACKLOG_EVENT = "backlog"


async def session_frames(
    services: session_models.SessionStreamServices,
    session_id: SessionId,
    position: session_models.SessionStreamPosition,
    *,
    include_application: bool = True,
) -> AsyncGenerator[str]:
    """Yield frames for one session stream.

    Yields:
        Encoded data, heartbeat, or error frames.

    """
    try:
        async with aclosing(
            session_frame_loop(
                services.read_model,
                session_id,
                position,
                services.session_application if include_application else None,
                change_signal=services.changes,
            ),
        ) as frames:
            async for frame in frames:
                yield frame  # noqa: ASYNC119 -- The caller closes this stream generator.
    except Exception:  # noqa: BLE001 -- Audit failures after the stream headers have been sent.
        services.audit.error(
            str(session_id),
            "session data stream",
            stream_session_contract.SessionAudit(session_id=session_id),
        )
        yield sse.sse_frame("error", stream_session_contract.ErrorFrame(error="stream failed"))


async def session_frame_loop(
    session_data_repository: session_models.SessionDeltaReader,
    session_id: SessionId,
    position: session_models.SessionStreamPosition,
    session_application_service: session_models.SessionSnapshotReader | None,
    *,
    change_signal: ChangeSignal | None = None,
) -> AsyncGenerator[str]:
    """Send ready session data without waiting for the terminal.

    Read each later page on a change notice or when more rows remain.
    End the stream on a view switch.

    Yields:
        Encoded application, session-data, heartbeat, or reset frames.

    """
    signal = ChangeSignal() if change_signal is None else change_signal
    loop = asyncio.get_running_loop()
    state = session_models.SessionFrameState(
        position.cursor, None, loop.time(), view_revision=position.view_revision,
        entry_cursor=position.entry_cursor, more_to_read=True, changes=signal,
    )
    # Only the first read can replace a large replay with a new snapshot.
    # After that, send each live change, even when it takes several pages.
    reset_on_backlog = position.reset_on_backlog
    # A commit of another session does not wake this stream.
    with (
        signal.subscribe(session_changes(session_id)) as changed,
        signal.subscribe(lambda change: session_id in change.workspaces) as workspace,
    ):
        application = None
        try:
            while True:
                if session_application_service is not None and application is None:
                    application = asyncio.create_task(
                        application_updates.next_application_frame(
                            session_application_service, session_id, state, workspace,
                        ),
                    )
                if changed.is_set() or state.more_to_read:
                    changed.clear()
                    frame = await session_iteration(
                        session_data_repository, session_id, state, reset_on_backlog=reset_on_backlog,
                    )
                    reset_on_backlog = False
                    if frame is not None:
                        yield frame  # noqa: ASYNC119 -- The caller closes this stream generator.
                    if state.reset:
                        return
                if application is not None and application.done():
                    state.heartbeat_at = loop.time()
                    yield application.result()  # noqa: ASYNC119 -- The caller closes this stream generator.
                    application = None
                    continue
                beat = await application_updates.wait_frame(changed, application, state)
                if beat is not None:
                    yield beat  # noqa: ASYNC119 -- The caller closes this stream generator.
        finally:
            if application is not None:
                application.cancel()
                await asyncio.gather(application, return_exceptions=True)


async def session_iteration(
    session_data_repository: session_models.SessionDeltaReader,
    session_id: SessionId,
    state: session_models.SessionFrameState,
    *,
    reset_on_backlog: bool = False,
) -> str | None:
    """Read and present changes after a session notice.

    Returns:
        One session frame, a reset, or None when no data changed.

    """
    delta = await sse.off_loop(session_data_repository.delta, session_id, state.cursor, state.entry_cursor)
    state.entry_cursor = delta.entry_cursor
    state.more_to_read = not delta.complete
    if state.view_revision is None:
        state.view_revision = delta.view_revision
    switched = delta.view_revision != state.view_revision
    if switched or (reset_on_backlog and not delta.complete):
        state.reset = True
        reset = stream_session_contract.ViewReset(view_revision=delta.view_revision)
        return sse.sse_frame(RESET_EVENT if switched else BACKLOG_EVENT, reset)
    return session_delta_frame(delta, state, asyncio.get_running_loop().time())


def session_delta_frame(session_delta: SessionDelta, state: session_models.SessionFrameState, now: float) -> str | None:
    """Build the session-data frame from one nonempty delta.

    Returns:
        The encoded frame, or None if no session data changed.

    """
    if session_delta.empty:
        return None
    frame = sse.sse_frame(
        "sessionData",
        stream_session_contract.SessionStreamFrame(
            session=None if session_delta.session is None else mapper.session(session_delta.session),
            actors=tuple(mapper.actor(row) for row in session_delta.actors),
            entries=tuple(mapper.entry(session_entry) for session_entry in session_delta.entries),
        ),
        session_delta.cursor,
    )
    state.cursor = session_delta.cursor
    state.heartbeat_at = now
    return frame
