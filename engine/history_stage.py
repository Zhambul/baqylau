# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay closed sessions into candidate histories, compare them, and switch them after the drain."""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.models import canonical, documents

from core.work_queue import WorkKind
from engine import history_pages, stage_continuation
from engine.react import fold
from repository.contract.history_reprocessing import (
    HistoryComparison,
    HistoryReprocessing,
    HistoryStores,
    ReprocessingRefusedError,
    ReprocessingState,
)

if TYPE_CHECKING:
    from domain.ids import SessionId
    from engine.worker import EngineWorker
    from extensions.models.interpretations import StoredCanonicalFact
    from extensions.processing_contract import ExtensionProcessingBatch
    from repository.contract.folded_session import FoldedSession

DEFAULT_HISTORY = "default"
CONTINUATION_KEY = "history replay continuation"
REPLAY_FAILED_CODE = "host.replay_failed"
REPLAY_FAILED_MESSAGE = "A replayed input could not be interpreted, so the candidate history is incomplete."
UNFINISHED_CODE = "host.replay_unfinished"
UNFINISHED_MESSAGE = "The candidate history does not finish the session, so it cannot replace the live history."
SWITCH_REFUSED_CODE = "host.switch_refused"
LIFECYCLE_KINDS = ("session.started", "session.finished")


def reprocess(engine_worker: EngineWorker, sources: ExtensionProcessingBatch | None) -> None:
    """Advance candidate histories by one bounded pass, then run each requested switch.

    The switch runs after the reaction drain of the same pass, so the core
    consumer has read every live fact before the candidate replaces them.
    """
    histories = engine_worker.extension_services.histories
    if sources is None or histories is None:
        return
    replay = HistoryReplay(engine_worker, sources, histories)
    work = replay.build_pending()
    for candidate in histories.candidates.in_state(ReprocessingState.SWITCHING):
        replay.switch(candidate)
    stage_continuation.continue_stage(engine_worker.work_queue, WorkKind.CANONICAL, CONTINUATION_KEY, worked=work > 0)


class HistoryReplay:
    """Keep the engine worker, the retained batch, and the history store for one pass."""

    def __init__(
        self,
        engine_worker: EngineWorker,
        sources: ExtensionProcessingBatch,
        history_stores: HistoryStores,
    ) -> None:
        """Store the pass services."""
        self.engine_worker = engine_worker
        self.sources = sources
        self.histories = history_stores.candidates
        self.sessions = history_stores.sessions
        self.translators = engine_worker.interpreter.translation.replay_translators

    def build_pending(self) -> int:
        """Replay one bounded page of each building candidate, or settle a complete one.

        Returns:
            The number of replayed inputs, so the caller can continue the work.

        """
        building = self.histories.in_state(ReprocessingState.BUILDING)
        return sum(self._build(candidate) for candidate in building)

    def switch(self, history_reprocessing: HistoryReprocessing) -> None:
        """Fold the requested history and switch it.

        A history that does not finish the session fails. For example, a
        switch back moves the first candidate's facts to a new archive, and
        its retired row keeps no facts. A history that can never have the live
        input and facts fails. Another refused switch returns the history to
        ready with its reason.
        """
        history_revision = history_reprocessing.history_revision
        facts = self.sessions.session_facts(history_reprocessing.session_id, history_revision)
        if _last_lifecycle(facts) != "session.finished":
            self.histories.settle(
                history_revision, ReprocessingState.FAILED, diagnostic=_diagnostic(UNFINISHED_CODE, UNFINISHED_MESSAGE),
            )
            return
        folded = fold.fold_session(self.engine_worker.reaction_loop.dependencies, fold.core_events(facts))
        try:
            self.histories.switch(history_revision, folded)
        except ReprocessingRefusedError as error:
            self.histories.settle(
                history_revision, ReprocessingState.FAILED if error.stale else ReprocessingState.READY,
                diagnostic=_diagnostic(SWITCH_REFUSED_CODE, str(error)),
            )

    def fold(self, session_id: SessionId, history_revision: str) -> FoldedSession:
        """Fold one session's core facts of one history with the live writers.

        Returns:
            The folded read model.

        """
        facts = self.sessions.session_facts(session_id, history_revision)
        return fold.fold_session(self.engine_worker.reaction_loop.dependencies, fold.core_events(facts))

    def _build(self, history_reprocessing: HistoryReprocessing) -> int:
        """Replay one bounded page of one candidate, or settle it when it read every input.

        Returns:
            The number of replayed inputs.

        """
        history_revision = history_reprocessing.history_revision
        originals = self.sessions.unread_observations(
            history_reprocessing.session_id,
            history_revision,
            history_reprocessing.replay_cursor,
            history_pages.REPLAY_PAGE,
        )
        if not originals:
            self._settle(history_reprocessing)
            return 0
        core = self.translators.interpretation(history_revision)
        try:
            done = history_pages.replay_page(self.sources, core, originals, history_revision)
        except Exception:  # noqa: BLE001 -- One failed replay fails its candidate, never the live history.
            self.translators.release(history_revision)
            self.histories.settle(
                history_revision, ReprocessingState.FAILED,
                diagnostic=_diagnostic(REPLAY_FAILED_CODE, REPLAY_FAILED_MESSAGE),
            )
            return 0
        self.histories.advance(history_revision, done[-1].cursor)
        return len(done)

    def _settle(self, history_reprocessing: HistoryReprocessing) -> None:
        self.translators.release(history_reprocessing.history_revision)
        session_id, history_revision = history_reprocessing.session_id, history_reprocessing.history_revision
        candidate_facts = self.sessions.session_facts(session_id, history_revision)
        comparison = self._compare(session_id, history_revision, len(candidate_facts))
        if _last_lifecycle(candidate_facts) != "session.finished":
            failed = _diagnostic(UNFINISHED_CODE, UNFINISHED_MESSAGE)
            self.histories.settle(history_revision, ReprocessingState.FAILED, comparison, failed)
            return
        self.histories.settle(history_revision, ReprocessingState.READY, comparison)

    def _compare(self, session_id: SessionId, history_revision: str, candidate_facts: int) -> HistoryComparison:
        live = self.fold(session_id, DEFAULT_HISTORY)
        candidate = self.fold(session_id, history_revision)
        return HistoryComparison(
            live_facts=len(self.sessions.session_facts(session_id, DEFAULT_HISTORY)),
            candidate_facts=candidate_facts,
            live_entries=len(live.entries),
            candidate_entries=len(candidate.entries),
            equal_entries=fold.equal_entries(live, candidate),
        )


def _last_lifecycle(facts: tuple[StoredCanonicalFact, ...]) -> str | None:
    for stored in reversed(facts):
        kind = canonical.fact_type(stored.fact)
        if kind in LIFECYCLE_KINDS:
            return kind
    return None


def _diagnostic(code: str, message: str) -> str:
    return documents.Diagnostic(code=code, message=message).model_dump_json()
