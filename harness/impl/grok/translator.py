# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate Grok hooks and correlate native tool events."""

from domain import (
    event_actor,
    event_conversation,
    event_session,
    event_shell,
    event_work,
    ids,
    outcomes,
    records,
)
from domain.event_base import CanonicalEvent, EventPayload
from domain.messaging import ActorRole
from harness.contract import HarnessTranslator
from harness.impl.grok import background, planning, state, turns
from harness.impl.grok.gateway import Hook
from harness.impl.grok.records import Activity
from harness.models import raw_event_builders as builders, translation_stages as stages
from harness.models.raw_events import RawEvent, TranslationResult


def _lifecycle(raw_event: RawEvent, hook: Hook) -> tuple[CanonicalEvent[EventPayload], ...]:
    if raw_event.parent_actor_id:
        return ()
    if hook.hook_event_name == "SessionStart":
        return builders.session_run_started_events(
            raw_event,
            event_session.SessionStarted(hook.cwd, raw_event.source_name, None, None, None, None, None),
            event_actor.ActorStarted("Grok", ActorRole.LEAD),
            occurred_at=hook.timestamp.timestamp(),
        )
    if hook.hook_event_name == "SessionEnd":
        return (
            builders.session_run_finished_event(
                raw_event,
                event_session.SessionFinished(outcomes.Outcome.UNKNOWN, hook.reason),
            ),
        )
    return ()


def _selection(raw_event: RawEvent) -> TranslationResult:
    name = state.MODEL if raw_event.source_type == "launch" else raw_event.source_name
    selected = state.fact(name, raw_event.payload)
    event = builders.canonical_event(
        raw_event,
        builders.CanonicalEventDraft(
            raw_event.source_type,
            raw_event.source_position,
            name,
            selected,
        ),
    )
    return TranslationResult((event,), records.RecordedTranslationDecision.TRANSLATED)


def _draft(raw_event: RawEvent, record: Activity, payload: EventPayload) -> builders.CanonicalEventDraft:
    timestamp = record.timestamp.timestamp()
    if isinstance(payload, event_work.TaskChanged):
        return builders.CanonicalEventDraft(
            "task",
            payload.task_id,
            raw_event.source_position,
            payload,
            record.prompt_id,
            timestamp,
        )
    if isinstance(payload, event_shell.ShellFinished):
        return builders.CanonicalEventDraft("shell", payload.shell_id, "finished", payload, record.prompt_id, timestamp)
    if isinstance(payload, event_conversation.TurnAborted) and record.prompt_id:
        # Use the same identity as the close control for one cancelled turn.
        return builders.CanonicalEventDraft("turn", record.prompt_id, "aborted", payload, record.prompt_id, timestamp)
    return builders.CanonicalEventDraft(
        "hook",
        raw_event.source_position,
        type(payload).__name__,
        payload,
        record.prompt_id,
        timestamp,
    )


class GrokTranslator(HarnessTranslator):
    """Use the native prompt ID to match a reply to its turn."""

    def __init__(self) -> None:
        """Keep separate prompt state for each actor."""
        self.turns: dict[tuple[ids.SessionId, ids.ActorId], turns.Turn] = {}

    def translate(
        self,
        raw_event: RawEvent,
        *,
        translation_stage: stages.TranslationStage = stages.TranslationStage.COMPLETE,
    ) -> TranslationResult:
        """Read one hook for the requested stage.

        Returns:
            The events that apply to this stage.

        Raises:
            ValueError: If the session identity changed.

        """
        if raw_event.source_type == background.SOURCE and translation_stage != stages.TranslationStage.LIFECYCLE:
            return background.translate(raw_event)
        if raw_event.source_type in {"launch", "state"} and translation_stage != stages.TranslationStage.LIFECYCLE:
            return _selection(raw_event)
        if raw_event.source_type != "hook":
            return stages.empty_result(translation_stage)
        hook = Hook.model_validate_json(raw_event.payload)
        if str(hook.session_id) not in {raw_event.session_id, raw_event.actor_id}:
            message = "Grok hook belongs to another session"
            raise ValueError(message)
        events = () if translation_stage == stages.TranslationStage.ACTIVITY else _lifecycle(raw_event, hook)
        if translation_stage != stages.TranslationStage.LIFECYCLE and not events:
            record = Activity.model_validate_json(raw_event.payload)
            turn = self.turns.setdefault((raw_event.session_id, raw_event.actor_id), turns.Turn())
            events = tuple(
                builders.canonical_event(raw_event, _draft(raw_event, record, payload))
                for payload in (*turn.apply(record), *planning.payloads(record, raw_event.actor_id))
            )
        if not events:
            return stages.empty_result(translation_stage)
        return TranslationResult(events, records.RecordedTranslationDecision.TRANSLATED)

    def release_session(self, session_id: ids.SessionId) -> None:
        """Release the session and all its children."""
        for key in tuple(self.turns):
            if key[0] == session_id:
                self.turns.pop(key)

    def separate_translator(self) -> HarnessTranslator:
        """Use the same translator for replay.

        Returns:
            A reader with independent turn state.

        """
        return GrokTranslator()
