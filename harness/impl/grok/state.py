# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the session state that Grok saves between hooks."""

from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from domain import event_session, event_telemetry, references, usage, work_state
from domain.event_base import EventPayload
from domain.ids import SessionId

EFFORT = "grok-session-effort"
MODEL = "grok-session-model"
META = "meta.json"
USAGE = "usage.json"


class Metadata(BaseModel):
    """Read the native title."""

    title: str | None = None


class Totals(BaseModel):
    """Read cumulative counters. Grok includes cache hits in the input count."""

    input_tokens: int = Field(alias="inputTokens")
    output_tokens: int = Field(alias="outputTokens")
    read: int = Field(0, alias="cachedReadTokens")
    write: int = Field(0, alias="cacheCreationTokens")
    cost: Decimal | None = Field(None, alias="costUsd")


class Report(BaseModel):
    """Read one session report."""

    session: Totals
    session_id: SessionId = Field(alias="sessionId")

    @classmethod
    def read(cls, payload: bytes) -> bytes:
        """Keep only the cumulative counters.

        Returns:
            The counters for replay.

        """
        return cls.model_validate_json(payload).model_dump_json(by_alias=True).encode()


def selection(path: Path) -> str:
    """Read the current text value for a control confirmation.

    Returns:
        The title, model or effort, or an empty string if unavailable.

    """
    try:
        return _selection(path.name, path.read_bytes())
    except (OSError, ValueError):
        return ""


def _selection(name: str, payload: bytes) -> str:
    if name == USAGE:
        return Report.read(payload).decode()
    if name == META:
        return Metadata.model_validate_json(payload).title or ""
    lines = payload.decode().strip().splitlines()
    return lines[-1] if lines else ""


def observation(path: Path, payload: bytes) -> bytes:
    """Keep the fields that can change session state.

    Returns:
        The native value or an empty record while Grok writes the file.

    """
    try:
        return _selection(path.name, payload).encode()
    except (ValidationError, UnicodeError):
        return b""


def fact(name: str, payload: bytes) -> EventPayload:
    """Translate a saved state observation.

    Returns:
        One selection, title or usage fact.

    """
    if name == USAGE:
        report = Report.model_validate_json(payload)
        total = report.session
        return event_telemetry.UsageReported(
            usage.UsageScope.SESSION,
            report.session_id,
            None,
            None,
            usage.TokenUsage(
                max(0, total.input_tokens - total.read - total.write),
                total.output_tokens,
                total.read,
                total.write,
            ),
            cumulative=True,
            cost_in_usd=total.cost,
        )
    text = payload.decode()
    if name == EFFORT:
        return event_session.EffortChanged(None, text, work_state.EffortChangeReason.REPORTED_BY_HARNESS)
    if name == META:
        return event_session.SessionTitleChanged(text, work_state.TitleOrigin.SUMMARY)
    return event_session.ModelChanged(
        None,
        references.ModelReference(text, text),
        work_state.ModelChangeReason.REPORTED_BY_HARNESS,
    )
