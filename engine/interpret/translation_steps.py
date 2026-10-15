# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate one input with a selected harness translator: the live one, or the separate one of a replay."""

from collections.abc import Callable

from baqylau_extension_api.models import content, events

from domain import records
from engine.interpret import consistency, dependencies, extension_mapping
from extensions.models.interpretation_steps import CoreActivityStep, CoreLifecycleStep
from harness.contract import CoreTranslator, HarnessPlugin, HarnessTranslator
from harness.models import raw_events, translation_stages as stages

# Select the translator of a harness: the live one, or the separate one of a replay.
HarnessTranslatorChoice = Callable[[HarnessPlugin], HarnessTranslator]


def live_translator(harness_plugin: HarnessPlugin) -> HarnessTranslator:
    """Select the live translator of a harness.

    Returns:
        The translator that the live input uses.

    """
    return harness_plugin.translator


def lifecycle_step(
    services: dependencies.InterpreterServices,
    harness_translator: HarnessTranslatorChoice,
    raw_event: raw_events.RawEvent,
) -> CoreLifecycleStep:
    """Record required output against original bytes without a worker content copy.

    Returns:
        Required facts and a byte reference to the immutable stored input.

    """
    plugin, translator = selected_translator(services, harness_translator, raw_event)
    translation = translate_safely(translator, raw_event, stages.TranslationStage.LIFECYCLE)
    return extension_mapping.lifecycle_step(raw_event, translation, plugin.harness_info.plugin_version)


def activity_step(
    services: dependencies.InterpreterServices,
    harness_translator: HarnessTranslatorChoice,
    raw_event: raw_events.RawEvent,
    source: events.RawInput,
    bundle: content.ContentBundle,
) -> CoreActivityStep:
    """Translate selected activity without an early canonical write.

    Returns:
        Recorded source content and a checked core translation decision.

    """
    plugin, translator = selected_translator(services, harness_translator, raw_event)
    translation, facts = extension_mapping.public_translation(raw_event, translate_safely(
        translator, extension_mapping.source_input(raw_event, source, bundle), stages.TranslationStage.ACTIVITY,
    ))
    return CoreActivityStep(
        source=source, content_snapshot=bundle, translator_version=plugin.harness_info.plugin_version,
        decision=translation.decision, reason=translation.reason, facts=facts,
    )


def selected_translator(
    services: dependencies.InterpreterServices,
    harness_translator: HarnessTranslatorChoice,
    raw_event: raw_events.RawEvent,
) -> tuple[HarnessPlugin, CoreTranslator]:
    """Select the core translator of a core source type, or else the selected harness translator.

    Returns:
        The input's harness plug-in and the translator for the input.

    """
    plugin = services.harnesses.plugin(raw_event.harness)
    core_translator = services.core_translators.get(raw_event.source_type)
    return plugin, harness_translator(plugin) if core_translator is None else core_translator


def translate_safely(
    core_translator: CoreTranslator,
    raw_event: raw_events.RawEvent,
    translation_stage: stages.TranslationStage = stages.TranslationStage.COMPLETE,
) -> raw_events.TranslationResult:
    """Translate one pass, and record a translator failure as a failed decision.

    Returns:
        The checked translation, or a failed decision.

    """
    try:
        translation = _checked_stage(core_translator, raw_event, translation_stage)
    except Exception as error:  # noqa: BLE001 - Store plugin failure as a translation decision.
        translation = raw_events.TranslationResult(
            (),
            records.RecordedTranslationDecision.TRANSLATION_FAILED,
            f"{type(error).__name__}: {error}",
        )
    else:
        translation = consistency.checked(raw_event, translation)
    return translation


def _checked_stage(
    core_translator: CoreTranslator, raw_event: raw_events.RawEvent, translation_stage: stages.TranslationStage,
) -> raw_events.TranslationResult:
    translation = core_translator.translate(raw_event, translation_stage=translation_stage)
    if stages.select_result(translation, translation_stage) != translation:
        message = "core translator returned facts outside its selected pass"
        raise ValueError(message)
    return translation
