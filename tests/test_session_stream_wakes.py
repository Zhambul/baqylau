# Copyright (c) 2026 Zhambyl Yermagambet
"""A session stream reads only after a commit of its own session, and gets each change of it in order.

Each commit woke every open stream, and each stream read its session, also
when its session did not change.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests import session_stream_wake_support as support

if TYPE_CHECKING:
    from pathlib import Path

FIRST_CURSOR = 10
IDLE_CHECK_SECONDS = 0.3
# The SSE ids of the two changes at cursors 11 and 12.
FIRST_ID = "id: 11"
SECOND_ID = "id: 12"
FIRST_ENTRY = "entry-one"
SECOND_ENTRY = "entry-two"


def _identity(frame: str) -> str:
    return frame.split("\n", 1)[0]


async def _check_idle_reads(tmp_path: Path) -> None:
    writer = support.stream_writer(tmp_path)
    frames = writer.follow(FIRST_CURSOR)
    pending = asyncio.create_task(anext(frames))
    await writer.commits_elsewhere(FIRST_CURSOR + 1)
    await asyncio.sleep(IDLE_CHECK_SECONDS)
    assert writer.store.reads == 1
    await writer.entry(support.SESSION, FIRST_ENTRY, FIRST_CURSOR + 2)
    assert FIRST_ENTRY in await asyncio.wait_for(pending, support.FRAME_WAIT_SECONDS)
    await frames.aclose()


async def _check_order(tmp_path: Path) -> None:
    writer = support.stream_writer(tmp_path)
    frames = writer.follow(FIRST_CURSOR)
    first = await writer.next_change(frames, FIRST_ENTRY, FIRST_CURSOR + 1)
    second = await writer.next_change(frames, SECOND_ENTRY, FIRST_CURSOR + 2)
    await frames.aclose()
    resumed = await writer.first_frame(FIRST_CURSOR + 1)
    assert [_identity(first), _identity(second)] == [FIRST_ID, SECOND_ID]
    assert _identity(resumed) == SECOND_ID
    assert SECOND_ENTRY in resumed
    assert FIRST_ENTRY not in resumed


def test_stream_sleeps_through_other_commits(tmp_path: Path) -> None:
    """Do not read after a commit of another session or of other data; read after a commit of the session."""
    asyncio.run(_check_idle_reads(tmp_path))


def test_stream_gets_each_change_in_order(tmp_path: Path) -> None:
    """Send each change of the session in cursor order, and resume after a reconnect at the cursor."""
    asyncio.run(_check_order(tmp_path))
