# Copyright (c) 2026 Zhambyl Yermagambet
"""Test canonical sessiondata api repository."""

from __future__ import annotations

import subprocess  # noqa: S404 -- Use CompletedProcess as the result of a mocked Git query.
from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import Mock, call

from api.sessiondata.list_routes import session_data_list
from core.git_status import RepositoryStatus
from core.repository import RepositoryQueries
from domain.ids import SessionId
from domain.session_state import SessionData
from tests import canonical_sessiondata_api_git as git_support, canonical_sessiondata_api_values as values

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_list_reads_git_once_per_live_directory() -> None:
    """Read each worktree once per list, including directories without Git."""
    other = replace(values.FACTS, session_id=SessionId("other"))
    linked = replace(values.FACTS, session_id=SessionId("linked"), working_directory="/linked")
    hidden = replace(values.FACTS, session_id=SessionId("hidden"), working_directory="/hidden")
    store = Mock()
    store.high_water_cursor.return_value = values.SESSION_LIST_CURSOR
    store.running.return_value = tuple(
        SessionData(session, (), cursor) for cursor, session in enumerate((values.FACTS, other, linked, hidden), 1)
    )
    terminal = Mock()
    terminal.shown_sessions.return_value = {values.SESSION: "1", other.session_id: "2", linked.session_id: "3"}
    repositories = Mock(spec=RepositoryQueries)
    repositories.recent_status.return_value = None
    repositories.project_directory.return_value = values.WORKING_DIRECTORY
    storage = Mock()
    storage.find.return_value = None

    result = session_data_list(store, terminal, repositories, storage)

    listed = [item.session.session_id for item in result.sessions]
    assert listed == [values.SESSION, other.session_id, linked.session_id]
    assert [item.window_id for item in result.sessions if item.live] == ["1", "2", "3"]
    assert repositories.recent_status.call_args_list == [
        call(values.WORKING_DIRECTORY, cursor=result.cursor),
        call(linked.working_directory, cursor=result.cursor),
    ]


def test_repo_identity_maps_linked_worktree(tmp_path: Path) -> None:
    """Verify repository identity maps a linked worktree to its main checkout."""
    source = tmp_path / "project"
    linked = tmp_path / "project-worktree"
    git_support.create_linked_worktree(source, linked)

    status = RepositoryQueries.status(str(linked))
    project_directory = RepositoryQueries.project_directory(str(linked))

    assert status is not None
    assert status.branch == "worktree"
    assert status.dirty is False
    assert status.worktree == linked.name
    assert project_directory == str(source)


def test_repo_status_uses_one_git_query(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify repository status uses one git query and handles detached head."""
    run_git = Mock(
        return_value=subprocess.CompletedProcess(
            (),
            0,
            "# branch.oid 1234567890abcdef\n# branch.head (detached)\n? untracked.txt\n",
            "",
        ),
    )
    monkeypatch.setattr(RepositoryQueries, "run_git", run_git)

    status = RepositoryQueries.status("/not-a-worktree")

    assert status == RepositoryStatus(branch="1234567", worktree=None, dirty=True)
    run_git.assert_called_once_with(
        "/not-a-worktree",
        "status",
        "--porcelain=v2",
        "--branch",
    )
