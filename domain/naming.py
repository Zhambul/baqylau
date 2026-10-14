# Copyright (c) 2026 Zhambyl Yermagambet
"""Durable automatic-title jobs."""

from dataclasses import dataclass
from enum import StrEnum

from domain.ids import SessionId

# The key of a job that names a session from its first prompt starts with this
# prefix and goes on with the session id. The worker queue holds only these
# jobs. A requested job runs in its request.
INITIAL_JOB_KEY_PREFIX = "initial:"


class NamingJobState(StrEnum):
    """Show the current state of an automatic naming job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class NamingJob:
    """Describe one durable automatic naming job."""

    key: str
    session_id: SessionId
    prompt: str
    state: NamingJobState = NamingJobState.PENDING
    title: str | None = None
    error: str | None = None
