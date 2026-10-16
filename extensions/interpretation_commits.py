# Copyright (c) 2026 Zhambyl Yermagambet
"""Commit live interpretations in arrival order, and let a verdict with no facts wait for the next commit.

Each commit writes each B-tree page that it changes. Before, each verdict had
its own commit. In a replay of one Claude session (298 raw events) into a copy
of a 6.8 GB store, the 298 verdict commits wrote 10,572 of the 13,481 pages
that the daemon wrote to the WAL. About two thirds of the raw events get a
verdict with no facts. Such a verdict changes nothing that a later proposal
reads: a proposal binds to the canonical head, and a decoder reads its last
state. So it waits, and the next commit writes it in the same transaction.
In the same replay, 133 commits wrote 8,846 pages. A proposal with facts or
a decoder step commits before the next proposal is made, as before.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from extensions import interpretation_health
from extensions.interpretation_contract import CoreInterpretation
from extensions.models.interpretation_steps import ExtensionTranslationStep
from extensions.models.interpretations import InterpretationCommit, InterpretationOutcome, InterpretationProposal
from extensions.models.observations import StoredObservation
from extensions.source_resources import SourceCallbacks
from repository.contract.interpretations import InterpretationRepository

if TYPE_CHECKING:
    from collections.abc import Iterator

# At most this many proposals wait, so that one commit holds the write lock
# for a short time only. In the replay, a commit of 20 took 36 ms on average.
WAITING_VERDICTS = 20


def can_wait(proposal: InterpretationProposal) -> bool:
    """Tell if the next proposal can be made before this one commits.

    Returns:
        True when the proposal has no facts and no decoder step.

    """
    if proposal.facts:
        return False
    return not any(isinstance(step, ExtensionTranslationStep) for step in proposal.steps)


@dataclass(frozen=True)
class _Proposed:
    """Keep a proposal with its original until its commit."""

    original: StoredObservation
    proposal: InterpretationProposal


@dataclass
class InterpretationCommits:
    """Commit proposals in order, then run their input reactions in the same order."""

    facts: InterpretationRepository
    core: CoreInterpretation
    callbacks: SourceCallbacks
    _waiting: list[_Proposed] = field(default_factory=list)

    def add(self, original: StoredObservation, proposal: InterpretationProposal) -> None:
        """Keep a proposal that can wait, or commit it with the proposals that wait."""
        self._waiting.append(_Proposed(original, proposal))
        if len(self._waiting) >= WAITING_VERDICTS or not can_wait(proposal):
            self.commit()

    def commit(self) -> None:
        """Write the waiting proposals in one transaction, then run their input reactions in order."""
        proposed = tuple(self._waiting)
        self._waiting.clear()
        if not proposed:
            return
        # The repository checks each complete commit before its write. A check
        # here also would check each proposal one more time.
        commits = tuple(
            InterpretationCommit.model_construct(proposal=waiting.proposal, completed_at=self.callbacks.clock())
            for waiting in proposed
        )
        for waiting, outcome in zip(proposed, self._outcomes(commits), strict=True):
            self._accept(waiting, outcome)

    def _outcomes(self, commits: tuple[InterpretationCommit, ...]) -> Iterator[InterpretationOutcome]:
        """Yield the outcome of each commit, in order.

        When the transaction fails, each proposal is written alone, as before
        this transaction. So the verdicts before a failed commit stay, and the
        failure stops the pass with its original still pending.

        Yields:
            The outcome of each commit, after the commit.

        """
        try:
            together = self.facts.record_interpretations(commits)
        except Exception:
            if len(commits) == 1:
                raise
            together = None
        if together is not None:
            yield from together
            return
        for commit in commits:
            yield self.facts.record_interpretation(commit)

    def _accept(self, waiting: _Proposed, outcome: InterpretationOutcome) -> None:
        self.core.accept_interpretation(waiting.original, outcome)
        interpretation_health.report_steps(waiting.proposal, self.callbacks.health)


@contextmanager
def ordered_commits(
    facts: InterpretationRepository, core: CoreInterpretation, callbacks: SourceCallbacks,
) -> Iterator[InterpretationCommits]:
    """Commit the waiting proposals at the end of a pass, also when the pass fails.

    Yields:
        The commits of one pass.

    """
    commits = InterpretationCommits(facts, core, callbacks)
    try:
        yield commits
    finally:
        commits.commit()
