# Copyright (c) 2026 Zhambyl Yermagambet
"""Serve session-data entry pages."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from api.common.mapper.values import content
from api.common.models.fields import SQLITE_INTEGER_LIMIT, SessionIdPath
from api.common.models.values.content import ContentResponse
from api.sessiondata import mapper
from api.sessiondata.models.entry import EntryPageResponse
from app.provider_session_storage import SessionDataStore
from domain.entry_shells import ShellFinishedBody
from domain.errors import UnknownReferenceError
from domain.ids import ActorId, CanonicalEventId, SessionId

router = APIRouter()

DEFAULT_ENTRY_LIMIT = 200
MAXIMUM_ENTRY_LIMIT = 1000


class HistoryQuery(BaseModel):
    """Select the actor and the content of a history page."""

    actor_id: ActorId | None = Field(default=None, min_length=1)
    include_shell_results: bool = True


class EntryPageQuery(HistoryQuery):
    """Set the bounds of a history page."""

    at: int | None = Field(default=None, ge=0, le=SQLITE_INTEGER_LIMIT)
    before: int | None = Field(default=None, ge=0, le=SQLITE_INTEGER_LIMIT)
    limit: int = Field(default=DEFAULT_ENTRY_LIMIT, ge=1, le=MAXIMUM_ENTRY_LIMIT)


@router.get("/sessionData/{session_id}/entries")
def session_entries(
    session_id: SessionIdPath,
    read_model: SessionDataStore,
    query: Annotated[EntryPageQuery, Query()],
) -> EntryPageResponse:
    """Return one oldest-first entry page.

    Returns:
        The entry page.

    """
    return mapper.entry_page(
        read_model.entries_page(
            SessionId(session_id),
            at=query.at,
            before=query.before,
            limit=query.limit,
            actor_id=query.actor_id,
        ),
        include_shell_results=query.include_shell_results,
    )


@router.get("/sessionData/{session_id}/shell-result")
def shell_result(
    session_id: SessionIdPath,
    entry_id: Annotated[CanonicalEventId, Query(min_length=1)],
    read_model: SessionDataStore,
) -> ContentResponse:
    """Read the output of one finished command.

    Returns:
        The command output.

    Raises:
        UnknownReferenceError: If the session has no result for this entry.

    """
    row = read_model.entry(SessionId(session_id), entry_id)
    if row is None or not isinstance(row.body, ShellFinishedBody) or row.body.result is None:
        message = "unknown shell result"
        raise UnknownReferenceError(message)
    return content(row.body.result)
