# Copyright (c) 2026 Zhambyl Yermagambet
"""Open Grok in a terminal tab."""

from dataclasses import dataclass

from pydantic import AliasPath, BaseModel, Field, ValidationError

from domain.ids import WindowId
from harness.contract import HarnessCatalog, HarnessLauncher, window_runs_session
from harness.models.catalog import CommandOption, EffortOption, HarnessCatalogSnapshot, ModelOption, QueryContext
from harness.models.controls import AttachmentReference
from harness.models.launch import LaunchRequest, LaunchResult, LaunchStatus
from harness.models.runtime import HarnessRuntimeConfig
from terminal.contract import TerminalPlugin
from terminal.launch import launch_tab_request
from terminal.models.tabs import EnvironmentVariable

CLI_DEFAULT = ModelOption("cli-default", "Grok CLI default", default=True)


class Choice(BaseModel):
    """Read a value of one model parameter."""

    code: str = Field(alias="value")
    label: str = Field(alias="displayName")

    def option(self, default: str) -> EffortOption:
        """Make one effort option.

        Returns:
            The choice with its default flag.

        """
        return EffortOption(self.code, self.label, self.code == default)


class Parameter(BaseModel):
    """Read an optional list of model settings."""

    id: str
    choices: tuple[Choice, ...] = Field((), validation_alias=AliasPath("parameterType", "enumParameter", "values"))


class NativeModel(BaseModel):
    """Read the model name from the Grok cache."""

    name: str
    display_name: str = Field(alias="clientDisplayName")
    settings: tuple[Parameter, ...] = Field((), alias="parameterDefinitions")

    def option(self) -> ModelOption:
        """Read the reasoning effort choices for this model.

        Returns:
            The model with one default effort if it supports effort.

        """
        choices = self._efforts()
        codes = tuple(choice.code for choice in choices)
        default = "medium" if "medium" in codes else next(iter(codes), "")
        efforts = tuple(choice.option(default) for choice in choices)
        return ModelOption(self.name, self.display_name, default=False, efforts=efforts)

    def _efforts(self) -> tuple[Choice, ...]:
        for setting in self.settings:
            if setting.id == "reasoning_effort":
                return setting.choices
        return ()


class ModelCache(BaseModel):
    """Read the model list for the current account."""

    models: dict[str, NativeModel]


@dataclass
class GrokCatalog(HarnessCatalog):
    """Use the local cache so that a menu request needs no network call."""

    runtime: HarnessRuntimeConfig

    def read(self, query_context: QueryContext) -> HarnessCatalogSnapshot:  # noqa: ARG002 -- The model list applies to all sessions.
        """List the native choices.

        Returns:
            The CLI default and any available models.

        """
        path = self.runtime.configuration_directory / "agent-host/models_cache.json"
        try:
            cache = ModelCache.model_validate_json(path.read_bytes())
        except (OSError, ValidationError):
            return HarnessCatalogSnapshot(models=(CLI_DEFAULT,))
        options = tuple(model.option() for model in cache.models.values())
        return HarnessCatalogSnapshot(
            commands=(CommandOption("compact", "Compact context", 1),), models=(CLI_DEFAULT, *options),
        )


@dataclass
class GrokLauncher(HarnessLauncher):
    """Start a new session or resume a saved session."""

    runtime: HarnessRuntimeConfig
    terminal: TerminalPlugin
    environment: tuple[EnvironmentVariable, ...]

    def launch(self, launch_request: LaunchRequest) -> LaunchResult:
        """Pass the selected options to the interactive CLI.

        Returns:
            The terminal window or the rejection reason.

        """
        if launch_request.account_id is not None:
            return LaunchResult(LaunchStatus.REJECTED, reason="Grok does not support account selection")
        arguments = [self.runtime.executable]
        session = launch_request.resume_session_id
        if session is not None:
            if window_runs_session(self.terminal.metadata.windows(), session, frozenset(("--resume", "-r"))):
                return LaunchResult(LaunchStatus.REJECTED, reason="session is already live")
            arguments.extend(("--resume", str(session)))
        if launch_request.model and launch_request.model != CLI_DEFAULT.model_name:
            arguments.extend(("--model", launch_request.model))
        if launch_request.effort:
            arguments.extend(("--reasoning-effort", launch_request.effort))
        text = prompt(launch_request.initial_text, launch_request.attachments)
        if text:
            arguments.extend(("--", text))
        home = EnvironmentVariable("GROK_HOME", str(self.runtime.configuration_directory))
        opened = self.terminal.tabs.open_tab(
            launch_tab_request(
                launch_request.working_directory,
                tuple(arguments),
                title="Grok",
                environment=(*self.environment, home),
            ),
        )
        if not opened.succeeded or opened.window_id is None:
            return LaunchResult(LaunchStatus.REJECTED, reason=opened.reason)
        return LaunchResult(LaunchStatus.STARTED, window_id=WindowId(str(opened.window_id)))


def prompt(text: str | None, attachments: tuple[AttachmentReference, ...]) -> str:
    """Use native file mentions for staged attachments.

    Returns:
        The input text with one mention per file.

    """
    mentions = tuple(f"@{attachment.local_path}" for attachment in attachments)
    if not mentions:
        return text or ""
    return "\n".join((*mentions, text or "Read the attached file."))
