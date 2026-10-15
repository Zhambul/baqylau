# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the inputs that decide when usage is read: open streams and running sessions."""

import asyncio
from unittest.mock import Mock

from api.sessiondata.stream_global_frames import global_frame_loop
from app.provider_usage import running_harnesses
from dashboard.services.application_updates import ApplicationUpdateState
from domain.ids import ActorId, SessionId
from harness.models.session import Session
from repository.contract.session_data import AggregateDelta, SessionDataRepository
from repository.contract.sessions import SessionRepository
from tests.canonical_sessiondata_api_stream_models import ApplicationSnapshots
from tests.harness_names import CODEX_HARNESS


async def _check_watch() -> None:
    repository = Mock(spec=SessionDataRepository)
    repository.changed_after.return_value = AggregateDelta((), (), 0)
    application = ApplicationSnapshots()
    stream = global_frame_loop(repository, 0, application, ApplicationUpdateState())
    await anext(stream)
    assert application.watchers == 1
    await stream.aclose()
    assert not application.watchers


def test_open_global_stream_watches() -> None:
    """Keep the application state fresh only while a global stream is open."""
    asyncio.run(_check_watch())


def test_running_sessions_name_harnesses() -> None:
    """Name each harness that has a running session once."""
    plugin = Mock()
    plugin.harness_info.name = CODEX_HARNESS
    session_repository = Mock(spec=SessionRepository)
    session_repository.watchable.return_value = (
        Session(SessionId("first"), ActorId("first"), "first", None, plugin=plugin),
        Session(SessionId("second"), ActorId("second"), "second", None, plugin=plugin),
    )

    assert running_harnesses(session_repository) == frozenset((CODEX_HARNESS,))
