# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a provider answer that is longer than one terminal row."""

from __future__ import annotations

import json
from contextlib import closing
from typing import TYPE_CHECKING

from domain.ids import HarnessName
from harness.runtime import default_harness_runtime_configs
from inference import commands, contract, runner as model_runner, runner_resources
from naming.title_answer import TITLE_FORMAT
from terminal.impl.pty import plugin as pty_plugin
from terminal.impl.pty.window import COLUMNS

if TYPE_CHECKING:
    from pathlib import Path

TITLE = "Fix login bug in auth service"
TIMEOUT_SECONDS = 10.0


def _claude_answer(padding: int) -> str:
    # The shape of `claude --print --output-format json --json-schema ...`.
    return json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "",
            "session_id": "x" * padding,
            "structured_output": {"title": TITLE},
        },
        separators=(",", ":"),
    )


def _wraps_at_a_space(answer: str) -> bool:
    title_start = answer.index(TITLE)
    row_end = COLUMNS - 1 - title_start % COLUMNS
    # The row ends inside the title, at one of its spaces.
    return TITLE[row_end : row_end + 1] == " "


def _answer_that_wraps_at_a_space() -> str:
    answers = map(_claude_answer, range(1, 2 * COLUMNS))
    return next(answer for answer in answers if _wraps_at_a_space(answer))


def test_title_keeps_space_at_terminal_wrap(tmp_path: Path) -> None:
    """Keep each space of a title that the terminal wraps to the next row.

    A screen row loses its last space, so a space at the end of a wrapped row
    was lost: the title became "Fix login bug in authservice".
    """
    answer_path = tmp_path / "answer.json"
    answer_path.write_text(f"{_answer_that_wraps_at_a_space()}\n", encoding="utf-8")
    candidate = commands.ProviderCandidate(
        HarnessName("claude_code"),
        "/bin/cat",
        lambda _prompt, _schema: ("cat", str(answer_path)),
    )
    terminal = pty_plugin.pty_plugin()
    runner = model_runner.ModelRunner(
        runner_resources.ModelRunnerResources(terminal, default_harness_runtime_configs(), TIMEOUT_SECONDS),
    )
    with closing(terminal):
        response = runner.send(
            candidate, contract.ModelPromptRequest("Name this session", "session-one", TITLE_FORMAT),
            runner.call_deadline(),
        )
    assert response.text == TITLE
