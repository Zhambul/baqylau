# Copyright (c) 2026 Zhambyl Yermagambet
"""Serve the session-data list and directory history."""

from functools import cache, partial

from fastapi import APIRouter

from api.sessiondata import lookups, mapper
from api.sessiondata.models.session_data import SessionDataListResponse
from app.provider_harness_sessions import Sessions
from app.provider_runtime import Repositories
from app.provider_session_storage import SessionDataStore
from app.provider_terminal import Terminal

router = APIRouter()


@router.get("/sessionData")
def session_data_list(
    read_model: SessionDataStore,
    terminal: Terminal,
    repositories: Repositories,
    session_storage: Sessions,
    *,
    include_repository: bool = True,
) -> SessionDataListResponse:
    """Return the live session-data list.

    Returns:
        The session-data list.

    """
    cursor = read_model.high_water_cursor()
    visible = read_model.running()
    live = terminal.shown_sessions(session_record.session.session_id for session_record in visible)
    # Sessions in one directory share its Git status. Use the list cursor
    # so a change in any of these sessions invalidates the previous read.
    status = cache(partial(repositories.recent_status, cursor=cursor))
    return SessionDataListResponse(
        cursor=cursor,
        sessions=tuple(
            mapper.session_data(
                session_record,
                window_id=live[session_record.session.session_id],
                repository_status=status(session_record.session.working_directory) if include_repository else None,
                project_directory=lookups.project_directory(
                    session_storage,
                    repositories,
                    session_record.session.session_id,
                    session_record.session.working_directory,
                ),
            )
            for session_record in visible
            if session_record.session.session_id in live
        ),
    )


@router.get("/sessionData/directories")
def session_directories(read_model: SessionDataStore) -> tuple[str, ...]:
    """Return session directories in recent-use order.

    Returns:
        The session directories.

    """
    return read_model.working_directories()
