# Copyright (c) 2026 Zhambyl Yermagambet
"""Application query for sessions offered by the resume picker."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from heapq import nlargest
from typing import TYPE_CHECKING

from domain.ids import HarnessName, SessionId
from domain.references import AccountReference, ModelReference

if TYPE_CHECKING:
    from core.repository import RepositoryQueries
    from domain.preferences import HiddenHarnesses
    from domain.session_state import SessionFacts
    from repository.contract.session_summaries import ResumeCandidate, SessionSummaries
    from terminal.adapter import TerminalAdapter

UNKNOWN_ACTIVITY_TIME = float(0)


@dataclass(frozen=True)
class ResumableSession:
    """Describe one session that the user can resume."""

    session_id: SessionId
    title: str | None
    last_activity_at: float
    active: bool
    harness: HarnessName
    model: ModelReference | None
    effort: str | None
    account: AccountReference | None


class ResumableSessionService:
    """Select recent sessions for the resume picker."""

    def __init__(
        self,
        session_summaries: SessionSummaries,
        terminal_adapter: TerminalAdapter,
        repository_queries: RepositoryQueries,
        result_limit: int,
        hidden_harnesses: HiddenHarnesses = tuple,
    ) -> None:
        """Create a query service with session and terminal readers."""
        self.read_model = session_summaries
        self.terminal = terminal_adapter
        self.repositories = repository_queries
        self.result_limit = result_limit
        self.hidden_harnesses = hidden_harnesses

    def sessions_for(
        self,
        working_directory: str,
        search: str | None,
    ) -> tuple[ResumableSession, ...]:
        """Return recent matching sessions for one working directory.

        Returns:
            Recent matching sessions for one working directory.

        """
        if not working_directory:
            return ()
        selected = self._matching_sessions(working_directory, (search or "").strip().lower())
        if not selected:
            return ()
        shown = self.terminal.sessions_on_screen_now(row.session.session_id for row in selected)
        return tuple(_resumable(row, shown) for row in selected)

    def _matching_sessions(self, working_directory: str, search_text: str) -> list[ResumeCandidate]:
        canonical = cache(self.repositories.canonical_directory)
        requested_directory = canonical(working_directory)
        candidates = self.read_model.resume_candidates(self.hidden_harnesses())
        matching = (
            row for row in candidates
            if _matches_search(row.session, search_text)
            and canonical(row.session.working_directory) == requested_directory
        )
        return nlargest(self.result_limit, matching, key=_last_activity)


def _resumable(resume_candidate: ResumeCandidate, shown: frozenset[SessionId]) -> ResumableSession:
    summary = resume_candidate.session
    return ResumableSession(
        session_id=summary.session_id,
        title=summary.title,
        last_activity_at=_last_activity(resume_candidate),
        active=summary.session_id in shown,
        harness=summary.harness,
        model=resume_candidate.model,
        effort=resume_candidate.effort,
        account=summary.account,
    )


def _last_activity(resume_candidate: ResumeCandidate) -> float:
    return resume_candidate.last_activity_at or resume_candidate.session.started_at or UNKNOWN_ACTIVITY_TIME


def _matches_search(session_facts: SessionFacts, search_text: str) -> bool:
    if not search_text:
        return True
    if search_text in str(session_facts.session_id).lower():
        return True
    return session_facts.title is not None and search_text in session_facts.title.lower()
