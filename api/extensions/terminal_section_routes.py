# Copyright (c) 2026 Zhambyl Yermagambet
"""Present the extension sections of a session's mirror or scoreboard pane."""

from dataclasses import dataclass
from typing import Annotated

from baqylau_extension_api.models.scopes import SessionScope
from baqylau_extension_api.terminal.models import MAX_VIEWPORT_SIZE, TerminalViewport
from fastapi import APIRouter, Depends, Query, Response
from fastapi.concurrency import run_in_threadpool

from api.extensions import terminal_models
from app.provider_extension_registry import Registry
from app.provider_extension_terminal import Snapshots
from app.provider_session_storage import SessionDataStore
from domain.ids import SessionId
from extensions.terminal_sections import pane_sections

router = APIRouter()
type ViewportSize = Annotated[int, Query(ge=1, le=MAX_VIEWPORT_SIZE)]


@dataclass(frozen=True)
class SectionRequest:
    """Name the session, the core pane, and its size."""

    session_id: SessionId
    pane: terminal_models.CorePane
    viewport: TerminalViewport


async def section_request(  # noqa: RUF029 -- FastAPI runs a synchronous dependency on a worker thread.
    session_id: str, pane: terminal_models.CorePane, columns: ViewportSize, rows: ViewportSize,
) -> SectionRequest:
    """Check the pane and its size.

    A coroutine with no wait, so FastAPI does not run it on a worker thread.

    Returns:
        The checked request.

    """
    return SectionRequest(SessionId(session_id), pane, TerminalViewport(columns=columns, rows=rows))


def section_scope(session_id: SessionId, sessions: SessionDataStore) -> SessionScope | None:
    """Read the lead actor scope of the session, or none for an unknown session.

    Each pane asks every few seconds. The scope needs only the session row,
    so the read does not decode the facts of each actor of the session.

    Returns:
        The scope of the lead actor, or None.

    """
    leads = sessions.lead_sessions((session_id,))
    return next(
        (
            SessionScope(
                session_id=lead.session.session_id, actor_id=lead.session.lead_actor_id, harness=lead.session.harness,
            )
            for lead in leads
        ),
        None,
    )


def section_reply(
    pane_section_request: SectionRequest, sessions: SessionDataStore, registry: Registry, snapshots: Snapshots,
) -> terminal_models.PaneSectionsResponse:
    """Read the scope and present the active session views that name the core pane.

    Returns:
        The sections for the session's lead actor, or none for an unknown session.

    """
    scope = section_scope(pane_section_request.session_id, sessions)
    if scope is None:
        return terminal_models.PaneSectionsResponse(views=(), unavailable=())
    with registry.read_snapshot() as read:
        found = pane_sections(
            read.snapshot.packages, snapshots, pane_section_request.pane, scope, pane_section_request.viewport,
        )
    return terminal_models.PaneSectionsResponse(views=found.views, unavailable=found.unavailable)


@router.get("/api/extension-terminal/sessions/{session_id}/{pane}")
async def extension_pane_sections(
    pane_section_request: Annotated[SectionRequest, Depends(section_request)],
    sessions: SessionDataStore, registry: Registry, snapshots: Snapshots, response: Response,
) -> terminal_models.PaneSectionsResponse:
    """Present the active session views that name this core pane.

    Returns:
        The sections for the session's lead actor, or none for an unknown session.

    """
    # Each pane asks every few seconds, so the store reads run on one worker
    # thread. FastAPI runs a synchronous route, its synchronous dependency and
    # the check of its reply on three worker threads, one after the other.
    response.headers["Cache-Control"] = "no-store"
    return await run_in_threadpool(section_reply, pane_section_request, sessions, registry, snapshots)
