# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep a candidate replay apart from the live translation, and continue it after a stop (C13)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from engine import history_pages
from engine.interpret.replay import ReplayTranslators
from repository.contract.history_reprocessing import ReprocessingState
from tests.extension_host import history_input_fixture as inputs, history_reprocessing_fixture as fixture

if TYPE_CHECKING:
    from pathlib import Path

# The type and turn of each live fact of the resumed turn.
ResumedFacts = list[tuple[str, str | None]]
_RESUMED_FACTS_SQL = (
    "SELECT event_type, turn_id FROM canonical_events WHERE history_revision='default' AND event_id IN "
    "(SELECT event_id FROM interpretation_events WHERE history_revision='default' AND raw_event_id IN (?, ?)) "
    "ORDER BY cursor"
)


class _StoppedError(Exception):
    """Stand for a daemon that stops between two transactions."""


def test_replay_leaves_live_translator(tmp_path: Path) -> None:
    """A replay does not translate with the live translator, and it does not release its state."""
    case = fixture.a_case(tmp_path)
    translator = case.pipeline.core.plugin.translator
    translator.reset_mock()

    fixture.build(case, case.histories.create(case.session_id).history_revision)

    translator.translate.assert_not_called()
    translator.release_session.assert_not_called()


def test_replay_keeps_resumed_live_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The user resumes the session while its candidate builds; the live turn is the same as without a replay.

    The replay must not share the live translator's state of the session, and
    its end must not release that state.
    """
    control = _resumed_facts(tmp_path / "control", monkeypatch, replay=False)
    with_replay = _resumed_facts(tmp_path / "replay", monkeypatch, replay=True)

    assert any(turn_id is not None for _, turn_id in control)
    assert with_replay == control


def test_stop_inside_page_keeps_candidate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The daemon stops after a replayed input commits and before the page end is recorded.

    The next process starts the page again with no replay translators. It
    does not interpret the input that the candidate already has again, so the
    candidate becomes ready.
    """
    monkeypatch.setattr(history_pages, "REPLAY_SECONDS", 0)
    case = fixture.a_case(tmp_path)
    candidate = case.histories.create(case.session_id)
    with patch.object(case.histories, "advance", side_effect=_StoppedError), pytest.raises(_StoppedError):
        case.replay().build_pending()
    assert case.stored(candidate.history_revision).replay_cursor == 0
    phase = case.pipeline.core.phase
    monkeypatch.setattr(phase, "replay_translators", ReplayTranslators(phase.dependencies.services))

    built = fixture.build(case, candidate.history_revision)

    assert built.state == ReprocessingState.READY
    assert built.comparison is not None
    assert built.comparison.candidate_facts == built.comparison.live_facts


def _resumed_facts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, replay: bool) -> ResumedFacts:
    case = fixture.a_case(tmp_path)
    candidate = None
    if replay:
        monkeypatch.setattr(history_pages, "REPLAY_SECONDS", 0)
        candidate = case.histories.create(case.session_id)
        assert case.replay().build_pending() == 1
    inputs.interpret_live(case, inputs.resumed_prompt())
    if candidate is not None:
        fixture.build(case, candidate.history_revision)
    inputs.interpret_live(case, inputs.resumed_reply())
    with case.database.read() as connection:
        rows = connection.execute(_RESUMED_FACTS_SQL, (inputs.PROMPT_TWO, inputs.REPLY_TWO)).fetchall()
    return [(row["event_type"], row["turn_id"]) for row in rows]
