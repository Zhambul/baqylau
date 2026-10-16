# Copyright (c) 2026 Zhambyl Yermagambet
"""Move the mark of a fact consumer only by a full step, so that most passes take no write lock.

Before, the first pass after each new fact moved the mark: in a replay of
298 raw events, 160 write transactions only moved marks.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import scope_heads
from tests import consumer_mark_support as marks
from tests.transaction_steps import TransactionSteps

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

# Enough scopes that the store settles its mark when it is made.
MARKED_SCOPES = scope_heads.MARK_STEP + 4
NEAR_HEAD = MARKED_SCOPES + 1
FAR_HEAD = MARKED_SCOPES + scope_heads.MARK_STEP


def test_mark_moves_by_a_full_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A pass after a few consumed facts stays a read; the pass after a full step moves the mark once."""
    steps = TransactionSteps(marks.settled_store(str(tmp_path / "main.db"), MARKED_SCOPES), monkeypatch)
    near, far = marks.session(0), marks.session(1)
    marks.add_head(steps.database, near, NEAR_HEAD)
    marks.advance(steps.database, near, NEAR_HEAD)

    assert (steps.count(marks.pending), steps.writes) == ((), 0)

    marks.add_head(steps.database, far, FAR_HEAD)
    marks.advance(steps.database, far, FAR_HEAD)

    assert (steps.count(marks.pending), steps.writes) == ((), 1)
    assert (steps.count(marks.pending), steps.writes) == ((), 0)


def test_pending_scope_is_found_below_a_late_mark(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A mark that did not move gives the same pending scopes, and the pass stays a read."""
    steps = TransactionSteps(marks.settled_store(str(tmp_path / "main.db"), MARKED_SCOPES), monkeypatch)
    done, waiting = marks.session(0), marks.session(1)
    marks.add_head(steps.database, done, NEAR_HEAD)
    marks.advance(steps.database, done, NEAR_HEAD)
    marks.add_head(steps.database, waiting, NEAR_HEAD + 1)

    assert (steps.count(marks.pending), steps.writes) == ((waiting,), 0)
