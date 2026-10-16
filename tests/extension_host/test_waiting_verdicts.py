# Copyright (c) 2026 Zhambyl Yermagambet
"""Write verdicts with no facts in the next commit, and keep each original's guarantees.

Before, each verdict had its own write transaction. Each transaction writes
each B-tree page that it changes, so most of the disk writes of one raw event
were the pages of its own verdict commit.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from repository.impl.sqlite import interpretation_writes
from repository.impl.sqlite.raw_events import SqliteRawEventRepository
from tests.extension_host import lifecycle_pipeline_fixture as fixture
from tests.plugin_tests import translation_stage_fixture as native
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from pathlib import Path
    from sqlite3 import Connection

    from extensions.models.interpretations import InterpretationCommit, InterpretationOutcome

QUIET_IDS = ("quiet-0", "quiet-1", "quiet-2")
# The prompt, the quiet records, and the session end.
ALL_INPUTS = len(QUIET_IDS) + 2
# The prompt has facts, so it commits alone. The quiet verdicts wait, and
# the session end commits them with it.
TRANSACTIONS = 2
REFUSED = "quiet-1"
_COMMIT = interpretation_writes.commit_interpretation


def _session(tmp_path: Path) -> fixture.LifecycleCase:
    """Record a prompt, quiet records, and the session end, in this order.

    A quiet record is a permission mode record: the translator gives it a
    verdict and no fact.

    Returns:
        The live pipeline with all inputs pending.

    """
    prompt = native.claude_prompt("count my commits")
    pipeline = fixture.installed(tmp_path, prompt)
    quiet = tuple(
        raw_event(
            {"type": "permission-mode", "permissionMode": "default", "sessionId": "fixture"},
            harness=prompt.harness, source_type="transcript",
            raw_event_id=raw_event_id, source_position=str(position),
        )
        for position, raw_event_id in enumerate(QUIET_IDS, start=1)
    )
    SqliteRawEventRepository(pipeline.pipeline.original.store.database).record((
        *quiet, native.claude_hook("SessionEnd"),
    ))
    return pipeline


def _stored(pipeline: fixture.LifecycleCase) -> tuple[dict[str, str], int]:
    """Read the verdicts and the size of the backlog.

    Returns:
        The decision of each raw event, and the number of pending raw events.

    """
    database = pipeline.pipeline.original.store.database
    with database.read() as connection:
        rows = connection.execute("SELECT raw_event_id, decision FROM interpretations").fetchall()
        backlog = connection.execute("SELECT COUNT(*) AS pending FROM pending_raw_events").fetchone()
    return dict(map(tuple, rows)), int(backlog["pending"])


def _refuse_one(connection: Connection, request: InterpretationCommit) -> InterpretationOutcome:
    """Refuse the commit of one quiet record, and commit the others.

    Returns:
        The outcome of the commit.

    Raises:
        ValueError: For the refused record.

    """
    if request.proposal.binding.raw_event_id == REFUSED:
        message = "refused for the test"
        raise ValueError(message)
    return _COMMIT(connection, request)


def test_quiet_verdicts_share_a_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The quiet verdicts and the session end commit together, after the prompt has its own commit.

    The session end binds to the head after the prompt's facts, so the
    prompt must commit before the next proposal.
    """
    pipeline = _session(tmp_path)
    database = pipeline.pipeline.original.store.database
    writes = Mock(wraps=database.write)
    monkeypatch.setattr(database, "write", writes)

    assert pipeline.pipeline.batch().interpret_pending(pipeline.core.phase, bool) == ALL_INPUTS

    verdicts, pending = _stored(pipeline)
    assert {verdicts[raw_event_id] for raw_event_id in QUIET_IDS} == {"ignored_nonsemantic"}
    assert verdicts["prompt"] == verdicts["SessionEnd"] == "translated"
    assert pending == 0
    assert writes.call_count == TRANSACTIONS


def test_a_yield_writes_the_waiting_verdicts(tmp_path: Path) -> None:
    """A pass that yields before the session end still commits the quiet verdicts before it."""
    pipeline = _session(tmp_path)
    # The pass asks after each original but the first: go on three times, then yield.
    yield_requested = Mock(side_effect=[False, False, False, True])

    assert pipeline.pipeline.batch().interpret_pending(
        pipeline.core.phase, bool, yield_requested=yield_requested,
    ) == ALL_INPUTS - 1

    verdicts, pending = _stored(pipeline)
    assert set(verdicts) == {"prompt", *QUIET_IDS}
    assert pending == 1


def test_a_failed_commit_keeps_earlier_verdicts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When one commit of a shared transaction fails, the verdicts before it commit alone, as before."""
    pipeline = _session(tmp_path)
    monkeypatch.setattr(interpretation_writes, "commit_interpretation", _refuse_one)
    batch = pipeline.pipeline.batch()

    with pytest.raises(ValueError, match="refused for the test"):
        batch.interpret_pending(pipeline.core.phase, bool)

    verdicts, pending = _stored(pipeline)
    assert set(verdicts) == {"prompt", "quiet-0"}
    assert pending == ALL_INPUTS - len(verdicts)
