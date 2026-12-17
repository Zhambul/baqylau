# Copyright (c) 2026 Zhambyl Yermagambet
"""Define harness event input and reaction contracts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from harness.models.translation_stages import TranslationStage

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from domain.ids import SessionId
    from harness.models.hooks import HarnessHookRequest, HarnessHookResponse
    from harness.models.raw_events import RawEvent, TranslationResult
    from harness.models.session import Session
    from harness.models.telemetry import (
        HarnessTelemetryRequest,
        HarnessTelemetryResponse,
        TelemetryContext,
    )


class HarnessRawEventSource(Protocol):
    """Read one native event feed after a resume position."""

    source_identity: str

    def watch_paths(self) -> tuple[str, ...]:
        """List files that can stay open between writes.

        Returns:
            File input paths, or no paths for a non-file source.

        """
        return ()

    def read(self, after_position: str | None) -> tuple[RawEvent, ...]:
        """Read raw events after the source position."""
        ...


class HarnessRawEventSources(Protocol):
    """Create and release raw-event sources for a session."""

    def for_session(self, session: Session) -> tuple[HarnessRawEventSource, ...]:
        """Return sources for the session."""
        ...

    def for_session_in_cycle(self, session: Session, _cycle: object, /) -> tuple[HarnessRawEventSource, ...]:
        """Get sources for one session. A harness can share its file scan across a pull.

        Returns:
            The session sources.

        """
        return self.for_session(session)

    def release_session(self, session_id: SessionId) -> None:
        """Release source readers for the session."""
        ...


class HarnessHookGateway(Protocol):
    """Convert one pushed hook delivery into raw events and a reply."""

    def receive_hook(
        self,
        harness_hook_request: HarnessHookRequest,
    ) -> HarnessHookResponse:
        """Receive one hook delivery."""
        ...


class HarnessTelemetryGateway(Protocol):
    """Convert one pushed telemetry delivery into raw events."""

    def receive_telemetry(
        self,
        harness_telemetry_request: HarnessTelemetryRequest,
        telemetry_context: TelemetryContext,
    ) -> HarnessTelemetryResponse:
        """Receive one telemetry delivery."""
        ...


class HarnessTranslator(Protocol):
    """Translate harness-native raw events."""

    def translate(
        self, raw_event: RawEvent, *, translation_stage: TranslationStage = TranslationStage.COMPLETE,
    ) -> TranslationResult:
        """Translate one pass without giving activity control of session lifecycle.

        LIFECYCLE receives the original input once, before extension calls. It
        must not process tools or turns. ACTIVITY receives each surviving or
        added input and must not change required session state. Release memory
        only after the host accepts a required session finish.
        """
        ...

    def release_session(self, session_id: SessionId) -> None:
        """Release transient session state."""
        ...

    def separate_translator(self) -> HarnessTranslator:
        """Return a translator with the same settings that shares no session state with this one.

        A history replay uses it. The user can resume a session while its
        replay runs, so the replay must not change the live state of the
        session, and the live translation must not change the replay's state.
        """
        ...


class CoreTranslator(Protocol):
    """Translate raw events from Baqylau services."""

    def translate(
        self, raw_event: RawEvent, *, translation_stage: TranslationStage = TranslationStage.COMPLETE,
    ) -> TranslationResult:
        """Translate a core input under the same lifecycle and activity split."""
        ...


class CanonicalEventReaction(Protocol):
    """React to every committed canonical event in order."""

    def react(self, canonical_event: CanonicalEvent[EventPayload]) -> None:
        """React to one canonical event."""
        ...
