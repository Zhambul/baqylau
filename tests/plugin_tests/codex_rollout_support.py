# Copyright (c) 2026 Zhambyl Yermagambet
"""Write small Codex rollouts and translate their lines."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.harness_names import CODEX_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from pathlib import Path

    from harness.models.raw_events import RawEvent
    from tests.plugin_tests.support_values import JsonValue

DEFAULT_MODE = "default"
START_TIME = 1789354401
YIELD_MILLISECONDS = 10_000


def rollout_lines(tmp_path: Path, documents: list[JsonValue]) -> list[RawEvent]:
    """Write the documents as a rollout file, and read each line as a raw event.

    Returns:
        One raw event for each line, with its byte position in the file.

    """
    source = tmp_path / fixture.ROLLOUT_JSONL_PATH
    texts = [f"{json.dumps(document)}\n" for document in documents]
    source.write_text("".join(texts), encoding=fixture.TEXT_ENCODING)
    # JSON text is ASCII, so the length of a line is its size in bytes.
    starts = [0]
    for text in texts[:-1]:
        starts.append(starts[-1] + len(text))
    pairs = zip(documents, starts, strict=True)
    return [_line(source, pair) for pair in pairs]


def _line(source: Path, pair: tuple[JsonValue, int]) -> RawEvent:
    document, start = pair
    line = raw_event(
        document,
        harness=CODEX_HARNESS,
        source_type=fixture.ROLLOUT_SOURCE,
        raw_event_id=f"line-{start}",
        source_position=str(start),
    )
    return replace(line, source_name=str(source))


def task_started(turn: str, mode: str = DEFAULT_MODE, started_at: float = START_TIME) -> JsonValue:
    """Build a turn start.

    Returns:
        The rollout document.

    """
    return {
        fixture.TYPE_FIELD: fixture.EVENT_MSG_ID,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.TASK_STARTED_ID,
            fixture.TURN_ID_FIELD: turn,
            fixture.STARTED_AT: started_at,
            "collaboration_mode_kind": mode,
        },
    }


def task_complete(turn: str) -> JsonValue:
    """Build a turn end.

    Returns:
        The rollout document.

    """
    return {
        fixture.TYPE_FIELD: fixture.EVENT_MSG_ID,
        fixture.PAYLOAD_FIELD: {fixture.TYPE_FIELD: "task_complete", fixture.TURN_ID_FIELD: turn},
    }


def plan_completed(turn: str) -> JsonValue:
    """Build a proposed plan.

    Returns:
        The rollout document.

    """
    return {
        fixture.TYPE_FIELD: fixture.EVENT_MSG_ID,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.ITEM_COMPLETED,
            fixture.TURN_ID_FIELD: turn,
            fixture.ITEM_FIELD: {
                fixture.TYPE_FIELD: "Plan",
                fixture.ID_FIELD: "plan-one",
                fixture.TEXT_FIELD: "# Plan",
            },
        },
    }


def exec_call(call_id: str, turn: str, command: str) -> JsonValue:
    """Build a command call of the code mode.

    Returns:
        The rollout document.

    """
    arguments = json.dumps({"cmd": command, "yield_time_ms": YIELD_MILLISECONDS})
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_ID,
            fixture.CALL_ID_FIELD: call_id,
            fixture.NAME_FIELD: fixture.EXEC,
            fixture.INPUT_FIELD: f"const r = await tools.exec_command({arguments}); text(r.output);\n",
            fixture.CHAT_METADATA_PASSTHROUGH_KIND: {fixture.TURN_ID_FIELD: turn},
        },
    }


def command_completed(process_id: str, turn: str, command: str) -> JsonValue:
    """Build the native completion of a command.

    Returns:
        The rollout document.

    """
    return {
        fixture.TYPE_FIELD: fixture.EVENT_MSG_ID,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.ITEM_COMPLETED,
            fixture.TURN_ID_FIELD: turn,
            fixture.ITEM_FIELD: {
                fixture.TYPE_FIELD: fixture.COMMAND_EXECUTION_KIND,
                fixture.ID_FIELD: f"exec-{process_id}",
                fixture.PROCESS_ID: process_id,
                fixture.COMMAND_FIELD: [fixture.BIN_ZSH_PATH, fixture.LOGIN_SHELL_OPTION, command],
                fixture.STATUS_FIELD: fixture.COMPLETED,
                fixture.STDOUT: "ok\n",
                fixture.EXIT_CODE: 0,
            },
        },
    }
