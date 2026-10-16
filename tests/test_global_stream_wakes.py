# Copyright (c) 2026 Zhambyl Yermagambet
"""The global stream reads after a change of a session or of the application state, and not after other commits."""

import asyncio
from unittest.mock import Mock

from api.sessiondata.stream_global_frames import global_frame_loop
from core.change_signal import STORE_CHANGE, Change
from dashboard.services.application_updates import ApplicationUpdateState
from repository.contract.session_data import AggregateDelta, SessionDataRepository
from tests.canonical_sessiondata_api_stream_models import ApplicationSnapshots
from tests.canonical_sessiondata_api_values import FACTS, SESSION

IDLE_CHECK_SECONDS = 0.3
FRAME_WAIT_SECONDS = 1


async def _check_other_data() -> None:
    repository = Mock(spec=SessionDataRepository)
    repository.changed_after.return_value = AggregateDelta((), (), 0)
    updates = ApplicationUpdateState()
    stream = global_frame_loop(repository, 0, ApplicationSnapshots(), updates)
    assert "event: application" in await anext(stream)
    pending = asyncio.create_task(anext(stream))
    await asyncio.to_thread(updates.changes.publish, STORE_CHANGE)
    await asyncio.sleep(IDLE_CHECK_SECONDS)
    repository.changed_after.assert_called_once_with(0)
    repository.changed_after.return_value = AggregateDelta((FACTS,), (), 1)
    updates.changes.publish(Change(frozenset((SESSION,))))
    assert "event: sessionData" in await asyncio.wait_for(pending, FRAME_WAIT_SECONDS)
    await stream.aclose()


def test_global_stream_sleeps_through_other_data() -> None:
    """Do not read after a commit that changed no session, and read after a session change."""
    asyncio.run(_check_other_data())
