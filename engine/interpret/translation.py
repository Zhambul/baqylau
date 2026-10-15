# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate raw events and update translation-input state."""

from collections.abc import Callable

from baqylau_extension_api.models import content, events, scopes

from audit.failures import FailureContext
from domain import event_base, event_session, ids, records
from engine.interpret import dependencies, extension_mapping, replay, snapshots, translation_steps as steps
from extensions.interpretation_contract import CoreInterpretation
from extensions.models.interpretation_steps import CoreActivityStep, CoreLifecycleStep
from extensions.models.interpretations import InterpretationOutcome
from extensions.models.observations import StoredObservation
from extensions.models.processing_input import observation_scope
from harness.contract import CanonicalEventReaction, HarnessPlugin
from harness.models import raw_events

TRANSLATION_BATCH_SIZE = 500
# A locked database makes one write wait 10 s, and the lock can stay for about
# a minute. The hook recorder uses the same number of attempts.
REACTION_ATTEMPTS = 6


class TranslationPhase(CoreInterpretation):
    """Translate unverdicted raw events and apply input reactions."""

    def __init__(
        self,
        interpreter_dependencies: dependencies.InterpreterDependencies,
        terminal_snapshot_cache: snapshots.TerminalSnapshotCache,
        audit_failure: Callable[[str, FailureContext], None],
    ) -> None:
        """Initialize the translation phase."""
        self.dependencies = interpreter_dependencies
        self.terminal_snapshots = terminal_snapshot_cache
        self.audit_failure = audit_failure
        # A candidate history's replay keeps separate translators between its pages.
        self.replay_translators = replay.ReplayTranslators(interpreter_dependencies.services)

    def translate(self) -> int:
        """Translate one batch of raw events.

        Returns:
            The number of processed events.

        """
        batch = self.dependencies.repositories.raw_events.unverdicted(TRANSLATION_BATCH_SIZE)
        for raw_event in batch:
            plugin, outcome = _translate_one(self.dependencies, raw_event)
            self._react_to(outcome)
            self._release_finished(plugin, raw_event.session_id, outcome)
        return len(batch)

    def translate_lifecycle(self, raw_event: raw_events.RawEvent) -> CoreLifecycleStep:
        """Record required output with the live translators.

        Returns:
            Required facts and a byte reference to the immutable stored input.

        """
        return steps.lifecycle_step(self.dependencies.services, steps.live_translator, raw_event)

    def translate_input(
        self, raw_event: raw_events.RawEvent, source: events.RawInput, bundle: content.ContentBundle,
    ) -> CoreActivityStep:
        """Translate selected activity with the live translators.

        Returns:
            Recorded source content and a checked core translation decision.

        """
        return steps.activity_step(self.dependencies.services, steps.live_translator, raw_event, source, bundle)

    def accept_interpretation(
        self, original: StoredObservation, outcome: InterpretationOutcome,
    ) -> None:
        """Run input reactions and session cleanup only after new core fact acceptance."""
        accepted = records.TranslationOutcome(extension_mapping.accepted_core(outcome.accepted), ())
        self._react_to(accepted)
        scope = observation_scope(original)
        if isinstance(scope, scopes.SessionScope) and accepted.accepted:
            plugin = self.dependencies.services.harnesses.plugin(ids.HarnessName(scope.harness))
            self._release_finished(plugin, ids.SessionId(scope.session_id), accepted)

    def _react_to(self, outcome: records.TranslationOutcome) -> None:
        if any(
            isinstance(canonical_event.payload, event_session.SessionStarted) for canonical_event in outcome.accepted
        ):
            self.terminal_snapshots.invalidate()
        for reaction in self.dependencies.services.inputs:
            for canonical_event in outcome.accepted:
                _react(reaction, canonical_event, self.audit_failure)

    def _release_finished(
        self,
        harness_plugin: HarnessPlugin,
        session_id: ids.SessionId,
        outcome: records.TranslationOutcome,
    ) -> None:
        has_finished = any(
            isinstance(canonical_event.payload, event_session.SessionFinished) for canonical_event in outcome.accepted
        )
        if not has_finished:
            return
        for name, release in (
            ("translation", harness_plugin.translator.release_session),
            ("source", harness_plugin.sources.release_session),
        ):
            try:
                release(session_id)
            except Exception:  # noqa: BLE001 - Record plugin cleanup failure and continue other cleanup.
                self.audit_failure(
                    f"{name} memory release",
                    FailureContext(session_id=session_id),
                )


def _react(
    canonical_event_reaction: CanonicalEventReaction,
    canonical_event: event_base.CanonicalEvent[event_base.EventPayload],
    audit_failure: Callable[[str, FailureContext], None],
) -> None:
    """Run one input reaction, and run it again after a failure.

    The fact is committed before its reactions run, so no later pass runs a
    failed reaction again. The input reactions write idempotent rows.
    """
    for attempt in range(1, REACTION_ATTEMPTS + 1):
        try:
            canonical_event_reaction.react(canonical_event)
        except Exception:  # noqa: BLE001 - Record a failed reaction and let other reactions run.
            if attempt == REACTION_ATTEMPTS:
                audit_failure(
                    type(canonical_event_reaction).__name__,
                    FailureContext(session_id=canonical_event.session_id, event_id=canonical_event.event_id),
                )
        else:
            return


def _translate_one(
    interpreter_dependencies: dependencies.InterpreterDependencies, raw_event: raw_events.RawEvent,
) -> tuple[HarnessPlugin, records.TranslationOutcome]:
    plugin, translator = steps.selected_translator(interpreter_dependencies.services, steps.live_translator, raw_event)
    outcome = interpreter_dependencies.repositories.canonical_events.record_translation(
        raw_event, plugin.harness_info.plugin_version, steps.translate_safely(translator, raw_event),
        interpreter_dependencies.runtime.clock(),
    )
    return plugin, outcome
