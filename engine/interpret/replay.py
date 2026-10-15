# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate replayed input with separate translators and run no input reactions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from engine.interpret import translation_steps as steps
from engine.interpret.dependencies import InterpreterServices
from extensions.interpretation_contract import CoreInterpretation

if TYPE_CHECKING:
    from baqylau_extension_api.models import content, events

    from extensions.models.interpretation_steps import CoreActivityStep, CoreLifecycleStep
    from extensions.models.interpretations import InterpretationOutcome
    from extensions.models.observations import StoredObservation
    from harness.contract import HarnessPlugin, HarnessTranslator
    from harness.models.raw_events import RawEvent


class ReplayTranslators:
    """Keep separate harness translators for each candidate history while it builds.

    The live translators keep in-memory state for each session, and the user
    can resume a session while its candidate builds. So a replay never uses a
    live translator. Each candidate gets separate translators. They keep their
    state from one replay page to the next, until the candidate ends.
    """

    def __init__(self, interpreter_services: InterpreterServices) -> None:
        """Start with no candidate."""
        self._services = interpreter_services
        # The separate translator of each candidate history and harness name.
        self._translators: dict[tuple[str, str], HarnessTranslator] = {}

    def interpretation(self, history_revision: str) -> ReplayInterpretation:
        """Give the core interpretation of one candidate's replay.

        Returns:
            The interpretation with the candidate's separate translators.

        """
        return ReplayInterpretation(
            self._services, lambda harness_plugin: self._separate(history_revision, harness_plugin),
        )

    def release(self, history_revision: str) -> None:
        """Remove the translators of a candidate that ended."""
        for key in tuple(self._translators):
            if key[0] == history_revision:
                self._translators.pop(key)

    def _separate(self, history_revision: str, harness_plugin: HarnessPlugin) -> HarnessTranslator:
        key = (history_revision, harness_plugin.harness_info.name)
        if key not in self._translators:
            self._translators[key] = harness_plugin.translator.separate_translator()
        return self._translators[key]


@dataclass(frozen=True)
class ReplayInterpretation(CoreInterpretation):
    """Translate a candidate history's input with its separate translators; change no live state."""

    services: InterpreterServices
    harness_translator: steps.HarnessTranslatorChoice

    def translate_lifecycle(self, raw_event: RawEvent) -> CoreLifecycleStep:
        """Translate required lifecycle facts with the candidate's translator.

        Returns:
            The lifecycle step.

        """
        return steps.lifecycle_step(self.services, self.harness_translator, raw_event)

    def translate_input(
        self, raw_event: RawEvent, source: events.RawInput, bundle: content.ContentBundle,
    ) -> CoreActivityStep:
        """Translate activity with the candidate's translator.

        Returns:
            The activity step.

        """
        return steps.activity_step(self.services, self.harness_translator, raw_event, source, bundle)

    def accept_interpretation(
        self, original: StoredObservation, outcome: InterpretationOutcome,
    ) -> None:
        """Run no input reaction for a replayed fact."""
