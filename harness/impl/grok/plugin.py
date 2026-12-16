# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the Grok plugin."""

from audit.recorder import AuditRecorder
from domain.events import SCHEMA_VERSION
from harness.contract import HarnessPlugin, SessionResumeRecorder
from harness.impl.grok import composer, controls, definition, gateway, launcher, sources, translator, usage
from harness.models.catalog import RewindModeOption
from harness.models.info import HarnessInfo
from harness.models.runtime import HarnessRuntimeConfig
from terminal.contract import TerminalPlugin
from terminal.models.tabs import EnvironmentVariable

HARNESS_INFO = HarnessInfo(
    definition.HARNESS,
    "Grok",
    "1",
    SCHEMA_VERSION,
    "grok",
    supports_attachments=True,
    supports_native_initial_naming=True,
    rewind_modes=(RewindModeOption("conversation", "Restore conversation"),),
)


def build_plugin(
    harness_runtime_config: HarnessRuntimeConfig,
    terminal_plugin: TerminalPlugin | None = None,
    _session_resume_recorder: SessionResumeRecorder | None = None,
    _audit_recorder: AuditRecorder | None = None,
    launch_environment: tuple[EnvironmentVariable, ...] = (),
) -> HarnessPlugin:
    """Connect the Grok hooks and the terminal.

    Returns:
        The installed plugin.

    """
    hooks = gateway.GrokHooks(harness_runtime_config.configuration_directory)
    return HarnessPlugin(
        HARNESS_INFO,
        sources.GrokSources(),
        translator.GrokTranslator(),
        hooks=hooks,
        catalog=launcher.GrokCatalog(harness_runtime_config),
        controller=controls.controller,
        composer=composer.GrokComposer(),
        usage=usage.GrokUsage(harness_runtime_config),
        launcher=None
        if terminal_plugin is None
        else launcher.GrokLauncher(
            harness_runtime_config,
            terminal_plugin,
            launch_environment,
        ),
    )


plugin = build_plugin(definition.default_runtime_config())
