# Copyright (c) 2026 Zhambyl Yermagambet
"""Send the prompt to the provider on its standard input, so a NUL or a large prompt fits.

A command-line argument cannot hold a NUL, and the system gives about 1 MiB to
all arguments together. The API accepts a prompt that is larger in UTF-8.
"""

from __future__ import annotations

import json
from contextlib import closing

from baqylau_extension_api.models.inference import MAX_PROMPT_LENGTH

from domain.ids import HarnessName
from harness.runtime import default_harness_runtime_configs
from inference import commands, contract, runner as model_runner, runner_resources
from naming.title_answer import TITLE_FORMAT
from terminal.impl.pty.plugin import pty_plugin

TITLE = "Fix login bug in auth service"
TIMEOUT_SECONDS = 10.0
# Each of these characters is 3 bytes in UTF-8.
LARGE_TEXT = "漢" * MAX_PROMPT_LENGTH


def _claude_answer() -> str:
    # The shape of `claude --print --output-format json --json-schema ...`.
    return json.dumps({
        "type": "result", "subtype": "success", "is_error": False, "result": "",
        "structured_output": {"title": TITLE},
    })


def test_provider_reads_a_large_prompt_with_a_nul() -> None:
    """The provider `cat` writes its standard input as its answer, so the answer shows the prompt that it got."""
    candidate = commands.ProviderCandidate(HarnessName("claude_code"), "/bin/cat", lambda _schema: ("cat",))
    terminal = pty_plugin()
    runner = model_runner.ModelRunner(
        runner_resources.ModelRunnerResources(terminal, default_harness_runtime_configs(), TIMEOUT_SECONDS),
    )
    prompt = f"{_claude_answer()}\n+binary\x00{LARGE_TEXT}\n"

    with closing(terminal):
        response = runner.send(
            candidate, contract.ModelPromptRequest(prompt, "session-one", TITLE_FORMAT), runner.call_deadline(),
        )

    assert response.text == TITLE
