# Copyright (c) 2026 Zhambyl Yermagambet
"""Expose complete mixed interpretation writes and bounded history reads."""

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
        with self.database.write(*_work_notices(checked), notify_readers=False) as connection:
            return interpretation_writes.commit_interpretation(connection, checked)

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
        notices = frozenset(notice for request in checked for notice in _work_notices(request))
        with self.database.write(*notices, notify_readers=False) as connection:
            return tuple(interpretation_writes.commit_interpretation(connection, request) for request in checked)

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


def _work_notices(request: InterpretationCommit) -> tuple[WorkKind, ...]:
    if request.proposal.binding.mode == "replay" or not request.proposal.facts:
        return ()
    core = (fact for fact in request.proposal.facts if isinstance(fact, CoreFact))
    if any(fact.payload.kind in {"session.started", "session.finished"} for fact in core):
        return WorkKind.CANONICAL, WorkKind.SOURCES
    return (WorkKind.CANONICAL,)
