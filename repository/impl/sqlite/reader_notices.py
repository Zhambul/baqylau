# Copyright (c) 2026 Zhambyl Yermagambet
"""Note what one write transaction changes, so that its commit wakes only the readers of that data.

The code that writes the session read model notes the session on the
transaction's connection. A view switch or a clear notes every session. The
commit publishes the note (`connection.NoticeConnection`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.change_signal import EVERY_SESSION, Change
from repository.impl.sqlite.connection import NoticeConnection

if TYPE_CHECKING:
    import sqlite3

    from domain.ids import SessionId


def note_sessions(connection: sqlite3.Connection, *session_ids: SessionId) -> None:
    """Note that the open write changes the read model of these sessions."""
    if session_ids and isinstance(connection, NoticeConnection):
        connection.change = connection.change.merge(Change(frozenset(session_ids)))


def note_every_session(connection: sqlite3.Connection) -> None:
    """Note that the open write can change the read model of every session."""
    if isinstance(connection, NoticeConnection):
        connection.change = connection.change.merge(EVERY_SESSION)


def note_workspace(connection: sqlite3.Connection, session_id: SessionId) -> None:
    """Wake only readers of this session's drafts and queue after the commit."""
    if isinstance(connection, NoticeConnection):
        connection.change = connection.change.merge(Change(workspaces=frozenset((session_id,))))
