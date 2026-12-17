# Copyright (c) 2026 Zhambyl Yermagambet
"""Serve one session-data aggregate."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import Field

from api.common.mapper.states import maybe_repository_status
from api.common.models.fields import SessionIdPath
from api.common.models.values.repository_status import RepositoryStatusResponse
from api.sessiondata import lookups, mapper
from api.sessiondata.entry_routes import MAXIMUM_ENTRY_LIMIT, EntryPageQuery, HistoryQuery, session_entries
from api.sessiondata.models.session_data import SessionDataResponse
from api.sessiondata.models.session_view import SessionViewResponse
from app.provider_harness_sessions import Sessions
from app.provider_runtime import Repositories
from app.provider_session_storage import SessionDataStore
from app.provider_terminal import Terminal
from domain.ids import ActorId, SessionId

router = APIRouter()


@dataclass(frozen=True)
class SnapshotSources:
    """Read current terminal and directory details for a session."""

    terminal: Terminal
    repositories: Repositories
    session_storage: Sessions


SnapshotDependency = Annotated[SnapshotSources, Depends(SnapshotSources)]


@router.get("/sessionData/{session_id}")
def session_data(
    session_id: SessionIdPath,
    read_model: SessionDataStore,
    sources: SnapshotDependency,
    *,
    include_repository: bool = True,
) -> SessionDataResponse:
    """Return one session-data aggregate.

    Returns:
        The session-data response.

    """
    session_record = lookups.found(read_model, SessionId(session_id))
    return mapper.session_data(
        session_record,
        window_id=lookups.live_window(sources.terminal, session_record),
        repository_status=sources.repositories.recent_status(
            session_record.session.working_directory, session_record.cursor,
        ) if include_repository else None,
        project_directory=lookups.project_directory(
            sources.session_storage,
            sources.repositories,
            session_record.session.session_id,
            session_record.session.working_directory,
        ),
    )


class SessionViewQuery(HistoryQuery):
    """Select a first page before the browser knows the lead actor id."""

    limit: int = Field(ge=1, le=MAXIMUM_ENTRY_LIMIT)
    lead_only: bool = False


@router.get("/sessionData/{session_id}/view")
def session_view(
    session_id: SessionIdPath,
    read_model: SessionDataStore,
    sources: SnapshotDependency,
    query: Annotated[SessionViewQuery, Query()],
) -> SessionViewResponse:
    """Read the session and its first page at the same cursor. The browser reads Git separately.

    Returns:
        The session and its first page.

    """
    snapshot = session_data(session_id, read_model, sources, include_repository=False)
    page = session_entries(
        session_id, read_model, EntryPageQuery(
            at=snapshot.cursor, limit=query.limit,
            actor_id=ActorId(snapshot.session.lead_actor_id) if query.lead_only else query.actor_id,
            include_shell_results=query.include_shell_results,
        ),
    )
    return SessionViewResponse(snapshot=snapshot, page=page)


@router.get("/sessionData/{session_id}/repository")
def session_repository(
    session_id: SessionIdPath, read_model: SessionDataStore, repositories: Repositories,
) -> RepositoryStatusResponse | None:
    """Read Git status for the directory of a known session.

    Returns:
        The Git status, if the directory has a repository.

    """
    session = lookups.found(read_model, SessionId(session_id))
    return maybe_repository_status(
        repositories.recent_status(session.session.working_directory, read_model.high_water_cursor()),
    )
