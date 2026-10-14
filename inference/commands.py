# Copyright (c) 2026 Zhambyl Yermagambet
"""Build isolated commands and environments for model providers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain.ids import HarnessName
from terminal.models.tabs import EnvironmentVariable

if TYPE_CHECKING:

    from harness.runtime import HarnessRuntimeConfig

INTERNAL_MODEL_VARIABLE = "BAQYLAU_INTERNAL_MODEL"


@dataclass(frozen=True)
class AnswerSchema:
    """Hold the JSON schema of an answer, and the path of the file with a copy of it."""

    text: str
    path: str


@dataclass(frozen=True)
class ProviderCandidate:
    """Describe one command-line model provider."""

    harness: HarnessName
    executable: str
    command: Callable[[str, AnswerSchema | None], tuple[str, ...]]


def codex_command(prompt: str, schema: AnswerSchema | None) -> tuple[str, ...]:
    """Build an isolated Codex command.

    Returns:
        Result items.

    """
    arguments = [
        "codex",
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--model",
        "gpt-5.6-luna",
    ]
    arguments.extend(
        (
            "--config",
            'model_reasoning_effort="low"',
            "--sandbox",
            "read-only",
        ),
    )
    if schema is not None:
        arguments.extend(("--output-schema", schema.path))
    arguments.extend(("--color", "never", "--json", *_prompt_arguments(prompt)))
    return tuple(arguments)


def claude_command(prompt: str, schema: AnswerSchema | None) -> tuple[str, ...]:
    """Build an isolated Claude command.

    Returns:
        Result items.

    """
    arguments = [
        "claude",
        "--print",
        "--safe-mode",
        "--no-session-persistence",
        "--tools",
        "",
        "--model",
        "haiku",
    ]
    arguments.extend(("--effort", "low", "--output-format", "json"))
    if schema is not None:
        arguments.extend(("--json-schema", schema.text))
    arguments.extend(_prompt_arguments(prompt))
    return tuple(arguments)


def _prompt_arguments(prompt: str) -> tuple[str, ...]:
    # A prompt can be a Markdown list, and the CLI reads an argument that
    # starts with "-" as an option.
    if prompt.startswith("-"):
        return ("--", prompt)
    return (prompt,)


def model_environment(
    harness: HarnessName,
    runtime_config: HarnessRuntimeConfig,
) -> tuple[EnvironmentVariable, ...]:
    """Build the isolated environment for one provider.

    Returns:
        Result items.

    """
    if harness == HarnessName("claude_code"):
        return _claude_environment(runtime_config)
    return (
        EnvironmentVariable(INTERNAL_MODEL_VARIABLE, "1"),
        EnvironmentVariable(
            "CODEX_HOME",
            str(runtime_config.configuration_directory),
        ),
    )


def _claude_environment(
    runtime_config: HarnessRuntimeConfig,
) -> tuple[EnvironmentVariable, ...]:
    environment = [EnvironmentVariable(INTERNAL_MODEL_VARIABLE, "1")]
    if not runtime_config.use_vendor_default_configuration:
        environment.append(
            EnvironmentVariable(
                "CLAUDE_CONFIG_DIR",
                str(runtime_config.configuration_directory),
            ),
        )
    if runtime_config.settings_file is not None:
        environment.append(
            EnvironmentVariable(
                "CLAUDE_CODE_MANAGED_SETTINGS_PATH",
                str(runtime_config.settings_file),
            ),
        )
    return tuple(environment)


PROVIDER_CANDIDATES = (
    ProviderCandidate(HarnessName("codex"), "codex", codex_command),
    ProviderCandidate(HarnessName("claude_code"), "claude", claude_command),
)
