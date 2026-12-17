# Copyright (c) 2026 Zhambyl Yermagambet
"""Read session summaries for the resume picker and the insights page."""

from dataclasses import dataclass
from typing import Protocol

from domain.actor_state import ActorUsage
from domain.ids import HarnessName
from domain.references import ModelReference
from domain.session_state import SessionFacts


@dataclass(frozen=True)
class ResumeCandidate:
    """Hold the last activity time and lead settings of a session."""

    session: SessionFacts
    last_activity_at: float | None
    model: ModelReference | None
    effort: str | None


@dataclass(frozen=True)
class ActorUsageSummary:
    """Keep the model name with the usage of one actor."""

    model_name: str | None
    usage: ActorUsage


@dataclass(frozen=True)
class SessionUsage:
    """Hold the usage of all actors in one session."""

    session: SessionFacts
    actors: tuple[ActorUsageSummary, ...]


class SessionSummaries(Protocol):
    """Read only the actor fields that each list needs."""

    def resume_candidates(self, hidden: tuple[HarnessName, ...]) -> tuple[ResumeCandidate, ...]:
        """Read session activity and lead settings for the resume picker."""
        ...

    def session_usage(self, hidden: tuple[HarnessName, ...]) -> tuple[SessionUsage, ...]:
        """Read session facts and actor usage for insights."""
        ...
