# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that the global stream resets a client that has an old view."""

import asyncio
from unittest.mock import Mock

from api.sessiondata.stream_global_frames import global_frame_loop
from dashboard.services.application_updates import ApplicationUpdateState
from repository.contract.session_data import AggregateDelta, SessionDataRepository
from tests.canonical_sessiondata_api_stream_models import ApplicationSnapshots


async def _check_view_switch_during_disconnect() -> None:
    repository = Mock(spec=SessionDataRepository)
    # A history switch moved the view to revision 1 while the client was away.
    repository.changed_after.return_value = AggregateDelta((), (), 0, view_revision=1)
    stream = global_frame_loop(repository, 0, ApplicationSnapshots(), ApplicationUpdateState(), view_revision=0)
    assert "event: application" in await anext(stream)
    assert "event: reset" in await asyncio.wait_for(anext(stream), 1)
    await stream.aclose()


def test_reconnect_with_an_old_view_gets_a_reset() -> None:
    """Reset a client that reconnects with the view revision of an earlier history.

    The global stream took its view revision from its first read, so a switch
    during a disconnect sent no reset, and the list kept stale rows.
    """
    asyncio.run(_check_view_switch_during_disconnect())
