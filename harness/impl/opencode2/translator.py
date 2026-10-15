# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate recorded OpenCode2 events without a memory-only join."""

from dataclasses import replace

from domain import event_actor, event_resource, event_session, ids, messaging, outcomes, records, work_state
from domain.event_base import CanonicalEvent, EventPayload
from harness.contract import HarnessTranslator
from harness.impl.opencode2 import output, payloads as native_payloads
from harness.impl.opencode2.records import TERMINAL_DETACHED, NativeRecord
from harness.models import raw_event_builders as builders, translation_stages as stages
from harness.models.raw_events import RawEvent, TranslationResult

SESSION_MOVED = "session.moved"
# The source type of a record that the native plugin sends as a hook.
HOOK_SOURCE = "hook"


def _starts(raw_event: RawEvent, native_record: NativeRecord) -> tuple[CanonicalEvent[EventPayload], ...]:
    session = native_record.session
    if raw_event.parent_actor_id is not None:
        return (builders.canonical_event(raw_event, builders.CanonicalEventDraft(
            "actor", str(raw_event.actor_id), "started",
            event_actor.ActorStarted(session.title or "subagent", messaging.ActorRole.CHILD),
        )),)
    run = builders.session_run_started_events(
        replace(raw_event, source_position=str(raw_event.session_id)),
        event_session.SessionStarted(session.location.directory, raw_event.source_name, None, None, None, None, None),
        event_actor.ActorStarted("opencode2", messaging.ActorRole.LEAD),
        native_run=_native_run(raw_event, native_record),
    )
    if session.title is None or raw_event.source_type == HOOK_SOURCE:
        return run
    return (*run, _run_title(raw_event, run[0], session.title))


def _run_title(
    raw_event: RawEvent, run_started: CanonicalEvent[EventPayload], title: str,
) -> CanonicalEvent[EventPayload]:
    """Give the native title that a run starts with, as a native rename gives it.

    A rename in the TUI is a summary title, and a title of the session start
    has precedence over a summary. So a start title hid each later rename.
    Only the log gives this title, because the log keeps each rename in order
    and a hook can arrive after a rename.

    Returns:
        The summary title of the run.

    """
    return builders.canonical_event(raw_event, builders.CanonicalEventDraft(
        "session_title", str(run_started.event_id), "started",
        event_session.SessionTitleChanged(title, work_state.TitleOrigin.SUMMARY),
    ))


def _native_run(raw_event: RawEvent, native_record: NativeRecord) -> str | None:
    """Name the run that a record starts.

    One terminal can show another session and then this session again in the
    same process, so the native plugin names each time that a terminal shows
    the session. A move gives the session to the instance of its new location,
    which starts a run there.

    Returns:
        The native run name, or None for the run of the process.

    """
    if raw_event.source_type == HOOK_SOURCE:
        return native_record.terminal_run
    return native_record.event.id if native_record.event.type == SESSION_MOVED else None


def _lifecycle(raw_event: RawEvent, native_record: NativeRecord) -> tuple[CanonicalEvent[EventPayload], ...]:
    """Start the run of a record, or finish the run of a terminal that shows another session now.

    Returns:
        The start or the finish of the run.

    """
    if raw_event.source_type != HOOK_SOURCE or native_record.event.type != TERMINAL_DETACHED:
        return _starts(raw_event, native_record)
    finished = event_session.SessionFinished(outcomes.Outcome.UNKNOWN, "terminal_reassigned")
    return (builders.session_run_finished_event(raw_event, finished, native_run=native_record.terminal_run),)


def _session_matches(native_record: NativeRecord) -> bool:
    session_id = native_record.native_session_id
    if session_id is not None:
        return session_id == native_record.session.id
    return native_record.event.type == "shell.exited" and native_record.shell is not None


def _phase(event_payload: EventPayload) -> str:
    if isinstance(event_payload, event_resource.FileAccessed):
        return f"FileAccessed:{event_payload.action}:{event_payload.path}"
    return type(event_payload).__name__


class OpenCodeTranslator(HarnessTranslator):
    """Translate each stored native_record independently."""

    def translate(
        self, raw_event: RawEvent, *, translation_stage: stages.TranslationStage = stages.TranslationStage.COMPLETE,
    ) -> TranslationResult:
        """Translate one native native_record.

        Returns:
            Validated session and conversation facts.

        Raises:
            ValueError: If the event names another session.

        """
        if raw_event.source_type == "foreground_output":
            if translation_stage == stages.TranslationStage.LIFECYCLE:
                return stages.empty_result(translation_stage)
            return output.translate(raw_event)
        native_record = NativeRecord.model_validate_json(raw_event.payload)
        if (
            (native_record.root_id or native_record.session.id) != raw_event.session_id
            or not _session_matches(native_record)
        ):
            message = "OpenCode2 event belongs to another session"
            raise ValueError(message)
        if raw_event.source_type == HOOK_SOURCE or translation_stage == stages.TranslationStage.LIFECYCLE:
            return stages.select_result(TranslationResult(
                _lifecycle(raw_event, native_record), records.RecordedTranslationDecision.TRANSLATED,
            ), translation_stage)
        events = tuple(
            builders.canonical_event(raw_event, builders.CanonicalEventDraft(
                "native", native_record.event.id, _phase(payload), payload,
                turn_id=ids.TurnId(native_record.turn_id) if native_record.turn_id else None,
                occurred_at=None if native_record.event.created is None else native_record.event.created / 1000,
            ))
            for payload in native_payloads.payloads(native_record)
        )
        return stages.select_result(TranslationResult(
            (*_starts(raw_event, native_record), *events),
            records.RecordedTranslationDecision.TRANSLATED,
        ), translation_stage)

    def release_session(self, session_id: ids.SessionId) -> None:
        """No session state is held by this translator."""

    def separate_translator(self) -> HarnessTranslator:
        """Return this translator, because it holds no session state.

        Returns:
            This translator.

        """
        return self
