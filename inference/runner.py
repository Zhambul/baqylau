# Copyright (c) 2026 Zhambyl Yermagambet
"""Run one model provider in an isolated terminal tab."""

from __future__ import annotations

import tempfile
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from inference import commands, contract, errors, output, provider_errors
from terminal.models import tabs as tab_models, viewport as viewport_models

if TYPE_CHECKING:
    from inference.runner_resources import ModelRunnerResources
    from terminal.models.values import WindowId

PROVIDER_ATTEMPT_TIMEOUT_SECONDS = 30.0
POLL_SECONDS = 0.05
PROMPT_FILE_NAME = "prompt"
OUTPUT_FILE_NAME = "output"
SCHEMA_FILE_NAME = "answer-schema.json"
# The provider reads the prompt from a file on its standard input. A
# command-line argument cannot hold a NUL, and the system limits all arguments
# to about 1 MiB together. The terminal wraps a long line at its width, and a
# screen row loses the space at its end. So the provider writes its standard
# output to a file, and its error output stays on the screen.
SHELL = "/bin/sh"
PROVIDER_SCRIPT = 'output="$1"; shift; exec "$@" < "$0" > "$output"'


@dataclass(frozen=True)
class CallDeadline:
    """Hold the end of one model call, over all of its provider attempts."""

    ends_at: float

    @classmethod
    def after(cls, seconds: float) -> CallDeadline:
        """Start a deadline now.

        Returns:
            The deadline that ends after the given time.

        """
        return cls(time.monotonic() + seconds)

    def remaining(self) -> float:
        """Return the time that is left.

        Returns:
            The seconds before the deadline, or a negative value after it.

        """
        return self.ends_at - time.monotonic()


class ModelRunner:
    """Run one provider command and read its terminal output."""

    def __init__(
        self,
        resources: ModelRunnerResources,
    ) -> None:
        """Create a runner with terminal and runtime configuration."""
        self.terminal = resources.terminal_plugin
        self.runtime_configs = resources.runtime_configs
        self.timeout_seconds = resources.timeout_seconds

    def call_deadline(self) -> CallDeadline:
        """Start the deadline of one model call.

        Returns:
            The deadline that all provider attempts of the call share.

        """
        return CallDeadline.after(self.timeout_seconds)

    def send(
        self,
        candidate: commands.ProviderCandidate,
        request: contract.ModelPromptRequest,
        deadline: CallDeadline,
    ) -> contract.ModelPromptResponse:
        """Run one provider attempt and return its answer.

        The attempt ends at its own time limit, or at the deadline of the
        call, whichever comes first.

        Returns:
            The model prompt response.

        """
        with ExitStack() as cleanup:
            directory = Path(cleanup.enter_context(
                tempfile.TemporaryDirectory(prefix="baqylau-model-"),
            ))
            schema = _answer_schema(request.answer_format, directory)
            output_path = directory / OUTPUT_FILE_NAME
            window_id = self._open(candidate, _prompt_file(request.prompt, directory), output_path, schema)
            cleanup.callback(self._close, window_id)
            return self._read_response(window_id, output_path, request.answer_format, deadline)

    def _open(
        self,
        candidate: commands.ProviderCandidate,
        prompt_path: Path,
        output_path: Path,
        schema: commands.AnswerSchema | None,
    ) -> WindowId:
        command = candidate.command(schema)
        provider_command = (candidate.executable, *command[1:])
        runtime_config = self.runtime_configs.for_harness(candidate.harness)
        opened = self.terminal.tabs.open_tab(
            tab_models.TabOpenRequest(
                working_directory=str(output_path.parent),
                command=(SHELL, "-c", PROVIDER_SCRIPT, str(prompt_path), str(output_path), *provider_command),
                title="Baqylau internal model",
                environment=commands.model_environment(candidate.harness, runtime_config),
            ),
        )
        if not opened.succeeded or opened.window_id is None:
            raise provider_errors.ProviderStartError(opened.reason)
        return opened.window_id

    def _read_response(
        self,
        window_id: WindowId,
        output_path: Path,
        answer_format: contract.AnswerFormat | None,
        deadline: CallDeadline,
    ) -> contract.ModelPromptResponse:
        self._wait_for_exit(window_id, deadline)
        time.sleep(POLL_SECONDS)
        screen = self.terminal.viewport.read_screen(
            viewport_models.ScreenReadRequest(window_id),
        )
        if not screen.succeeded or screen.text is None:
            raise provider_errors.ProviderOutputReadError(screen.reason)
        output_texts = (_file_text(output_path), screen.text)
        provider_output = "\n".join(text for text in output_texts if text)
        try:
            answer = output.answer_from_output(provider_output, answer_format)
        except errors.ProviderUnavailableError as error:
            raise provider_errors.ProviderOutputParseError(error, provider_output) from error
        return contract.ModelPromptResponse(answer)

    def _wait_for_exit(self, window_id: WindowId, deadline: CallDeadline) -> None:
        attempt = CallDeadline.after(min(deadline.remaining(), PROVIDER_ATTEMPT_TIMEOUT_SECONDS))
        while self.terminal.metadata.window_open(window_id):
            if attempt.remaining() <= 0:
                raise provider_errors.ProviderTimeoutError
            time.sleep(POLL_SECONDS)

    def _close(self, window_id: WindowId) -> None:
        self.terminal.tabs.close_tab(tab_models.TabCloseRequest(window_id))


def _answer_schema(answer_format: contract.AnswerFormat | None, directory: Path) -> commands.AnswerSchema | None:
    if answer_format is None:
        return None
    # The Codex CLI reads the schema from a file.
    schema_path = directory / SCHEMA_FILE_NAME
    schema_path.write_text(answer_format.schema_json, encoding="utf-8")
    return commands.AnswerSchema(answer_format.schema_json, str(schema_path))


def _prompt_file(prompt: str, directory: Path) -> Path:
    prompt_path = directory / PROMPT_FILE_NAME
    # A prompt from session text can hold a lone surrogate, which UTF-8 cannot encode.
    prompt_path.write_text(prompt, encoding="utf-8", errors="replace")
    return prompt_path


def _file_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        # The shell did not start the provider.
        return ""
