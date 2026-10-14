# Copyright (c) 2026 Zhambyl Yermagambet
"""A finishing output following ends only after its last chunk is committed."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from domain import ids, shells, work_state
from engine.interpret import output_source

if TYPE_CHECKING:
    from pathlib import Path

    from repository.contract.shell_output import ShellOutputRepository

SESSION = ids.SessionId("session-one")


class _Followings:
    """Keep followings in memory, as the shell output repository does."""

    def __init__(self, following: shells.ShellOutputFollowing) -> None:
        self.rows = [following]

    def remove(self, _session_id: ids.SessionId, _shell_id: ids.ShellId, source_path: str) -> None:
        self.rows = [row for row in self.rows if row.source_path != source_path]

    def find_for_session(self, _session_id: ids.SessionId) -> tuple[shells.ShellOutputFollowing, ...]:
        return tuple(self.rows)


def _finishing_following(output_path: Path) -> shells.ShellOutputFollowing:
    return shells.ShellOutputFollowing(
        session_id=SESSION,
        shell_id=ids.ShellId("shell-one"),
        harness=ids.HarnessName("claude_code"),
        actor_id=ids.ActorId("session-one:lead"),
        parent_actor_id=None,
        source_path=str(output_path),
        chunk_source_type="foreground_output",
        delete_source=True,
        initial_size=0,
        initial_modified_at=0,
        wait_for_source_change=False,
        until=work_state.ShellFollowUntil.SHELL_FINISHED,
        state=shells.ShellFollowState.FINISHING,
        created_at=0,
    )


def _read(followings: _Followings, after_position: str | None) -> tuple[str, ...]:
    raw_events = [
        raw_event
        for source in output_source.sources_for_session(cast("ShellOutputRepository", followings), SESSION)
        for raw_event in source.read(after_position)
    ]
    return tuple(raw_event.raw_event_id for raw_event in raw_events)


def test_last_chunk_read_again_after_failed_write(tmp_path: Path) -> None:
    """Read the last chunk again when the raw-event write did not commit it.

    The write can fail when the database is locked, or the daemon can stop
    before the commit. The following and its file must stay for the retry.
    """
    output_path = tmp_path / "shell.out"
    output_path.write_bytes(b"final line of the command\n")
    followings = _Followings(_finishing_following(output_path))

    first = _read(followings, None)
    retry = _read(followings, None)

    assert first
    assert retry == first


def test_committed_finish_ends_the_following(tmp_path: Path) -> None:
    """End the following and delete its file after the last chunk is committed."""
    output_path = tmp_path / "shell.out"
    output_path.write_bytes(b"final line of the command\n")
    followings = _Followings(_finishing_following(output_path))

    assert not _read(followings, output_source.FINISHED_POSITION)
    assert not followings.rows
    assert not output_path.exists()
