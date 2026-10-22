# Copyright (c) 2026 Zhambyl Yermagambet
"""Expose complete mixed interpretation writes and bounded history reads."""

from collections.abc import Iterable
from dataclasses import dataclass

from baqylau_extension_api.models.canonical import CoreFact, CoreStateSnapshot
from baqylau_extension_api.models.translation_inputs import TranslationState

from core.work_queue import WorkKind
from extensions.models import interpretation_reads, interpretation_snapshot as snapshots
from extensions.models.interpretations import InterpretationCommit, InterpretationOutcome
from repository.contract.interpretations import InterpretationRepository
from repository.impl.sqlite import interpretation_snapshot, interpretation_state, interpretation_writes
from repository.impl.sqlite.interpretation_fact_reads import SqliteFactReads


@dataclass
class SqliteInterpretationRepository(SqliteFactReads, InterpretationRepository):
    """Keep all writes inside the repository and all extension code outside the transaction."""

    def record_interpretation(self, request: InterpretationCommit) -> InterpretationOutcome:
        """Accept one validated complete proposal or preserve the original database.

        Returns:
            The accepted or converged stored bodies after commit.

        """
        checked = InterpretationCommit.model_validate(request)
        with self.database.write(notify_readers=False) as connection:
            outcome = interpretation_writes.commit_interpretation(connection, checked)
        self._put_work(_work_notices(checked, outcome))
        return outcome

    def record_interpretations(
        self, requests: tuple[InterpretationCommit, ...],
    ) -> tuple[InterpretationOutcome, ...]:
        """Accept several proposals in order, in one transaction, or preserve the original database.

        Each commit writes each B-tree page that it changes. One transaction
        writes the pages that the proposals share only once.

        Returns:
            The outcome of each proposal, in the order of the proposals.

        """
        checked = tuple(InterpretationCommit.model_validate(request) for request in requests)
        with self.database.write(notify_readers=False) as connection:
            outcomes = tuple(interpretation_writes.commit_interpretation(connection, request) for request in checked)
        self._put_work(frozenset(
            notice for request, outcome in zip(checked, outcomes, strict=True)
            for notice in _work_notices(request, outcome)
        ))
        return outcomes

    def translator_state(self, key: interpretation_reads.TranslationStateKey) -> TranslationState:
        """Capture complete state before calling the pure extension decoder.

        Returns:
            The current state, or explicit revision zero for an unused source.

        """
        selected = interpretation_reads.TranslationStateKey.model_validate(key)
        with self.database.read() as connection:
            return interpretation_state.read_state(connection, selected)

    def capture_prior_state(self, request: snapshots.PriorStateRequest) -> CoreStateSnapshot:
        """Capture exact scope state without loading a full page of large bodies.

        Returns:
            One bounded prefix and its actual completeness at the requested head.

        """
        selected = snapshots.PriorStateRequest.model_validate(request)
        with self.database.read() as connection:
            return interpretation_snapshot.capture_snapshot(connection, selected)

    def _put_work(self, work_kinds: Iterable[WorkKind]) -> None:
        """Wake the stages that read the new facts, after the commit."""
        if self.database.work_queue is not None:
            for work_kind in work_kinds:
                self.database.work_queue.put(work_kind)


def _work_notices(request: InterpretationCommit, outcome: InterpretationOutcome) -> tuple[WorkKind, ...]:
    """Wake the stages that read the new facts of a live commit.

    A deduplicated fact is already stored, and its own commit woke these
    stages. Each Claude Code hook proposes the start of its session again, so
    each hook started one more source pass and one more canonical stage that
    found nothing new.

    Returns:
        The canonical stage after a new fact, and the source stage also after a new session start or finish.

    """
    if request.proposal.binding.mode == "replay" or not outcome.accepted:
        return ()
    core = (stored.fact for stored in outcome.accepted if isinstance(stored.fact, CoreFact))
    if any(fact.payload.kind in {"session.started", "session.finished"} for fact in core):
        return WorkKind.CANONICAL, WorkKind.SOURCES
    return (WorkKind.CANONICAL,)
