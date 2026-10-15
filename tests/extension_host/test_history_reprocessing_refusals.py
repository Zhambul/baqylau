# Copyright (c) 2026 Zhambyl Yermagambet
"""Refuse reprocessing outside the safe boundary, and leave the live history unchanged (C13)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from repository.contract.history_reprocessing import ReprocessingRefusedError, ReprocessingState
from tests.extension_host import history_input_fixture as inputs, history_reprocessing_fixture as fixture

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from harness.models.raw_events import RawEvent


def test_open_session_is_refused(tmp_path: Path) -> None:
    """Only a finished session can be reprocessed; the live history does not change."""
    case = fixture.a_case(tmp_path)
    with case.database.write() as connection:
        connection.execute("UPDATE sessions SET lifecycle='running'")

    with pytest.raises(ReprocessingRefusedError, match="finished"):
        case.histories.create(case.session_id)


def test_changed_live_history_refuses_the_switch(tmp_path: Path) -> None:
    """A switch is refused when the live history changed after the candidate was made.

    The candidate can never catch up, so it fails, and the user can reprocess the session again.
    """
    case = fixture.a_case(tmp_path)
    live = case.facts()
    candidate = case.histories.create(case.session_id)
    fixture.build(case, candidate.history_revision)
    case.histories.settle(candidate.history_revision, ReprocessingState.SWITCHING)
    with case.database.write() as connection:
        connection.execute(
            "UPDATE history_reprocessings SET live_head=live_head-1 WHERE history_revision=?",
            (candidate.history_revision,),
        )

    case.replay().switch(candidate)

    stored = case.stored(candidate.history_revision)
    assert stored.state == ReprocessingState.FAILED
    assert stored.diagnostic is not None
    assert case.facts() == live


@pytest.mark.parametrize(("late_input", "reason"), [
    (inputs.late_reply, "live history changed"), (inputs.unknown_record, "did not read"),
], ids=["with-facts", "without-facts"])
def test_late_live_input_fails_candidate(tmp_path: Path, late_input: Callable[[], RawEvent], reason: str) -> None:
    """Input that the live history reads after the build is not in the candidate, so the switch fails it.

    The switch request does not accept the live history of that moment as the
    new base. Otherwise the switch moves the late facts and verdicts to the
    archive, and the feed loses them. An input with no fact does not change
    the live head, so the switch also requires a verdict for each input.
    """
    case = fixture.a_case(tmp_path)
    candidate = case.histories.create(case.session_id)
    assert fixture.build(case, candidate.history_revision).state == ReprocessingState.READY
    inputs.interpret_live(case, late_input())
    live = case.facts()
    case.histories.settle(candidate.history_revision, ReprocessingState.SWITCHING)

    case.replay().switch(case.stored(candidate.history_revision))

    stored = case.stored(candidate.history_revision)
    assert stored.state == ReprocessingState.FAILED
    assert reason in str(stored.diagnostic)
    assert case.facts() == live
    assert _verdicts(case, inputs.LATE_INPUT) == ["default"]


def test_emptied_retired_history_fails(tmp_path: Path) -> None:
    """A switch back moves the first candidate's facts to a new archive, so its retired row has no facts.

    The switch of that history fails, and the live history and the session's lifecycle do not change.
    """
    switch = fixture.switched(tmp_path)
    case = switch.case
    archive = case.archive()
    case.histories.settle(archive.history_revision, ReprocessingState.SWITCHING)
    case.replay().switch(archive)
    emptied = switch.candidate.history_revision
    assert case.stored(emptied).state == ReprocessingState.RETIRED
    case.histories.settle(emptied, ReprocessingState.SWITCHING)

    case.replay().switch(case.stored(emptied))

    assert case.stored(emptied).state == ReprocessingState.FAILED
    assert case.facts() == switch.live
    with case.database.read() as connection:
        assert connection.execute("SELECT lifecycle FROM sessions").fetchone()[0] == "finished"


def _verdicts(case: fixture.HistoryCase, raw_event_id: str) -> list[str]:
    with case.database.read() as connection:
        rows = connection.execute(
            "SELECT history_revision FROM interpretations WHERE raw_event_id=?", (raw_event_id,),
        ).fetchall()
    return [row[0] for row in rows]
