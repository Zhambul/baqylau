# Copyright (c) 2026 Zhambyl Yermagambet
"""Check Grok status and tab colors after each hook."""

import json
from collections.abc import Mapping
from http import HTTPStatus

from domain.content import content_text
from domain.event_conversation import MessageCreated, TurnFinished, TurnStarted
from domain.ids import SessionId
from engine.interpret.loop import Interpreter
from harness.hooks.recorder import OrderedHookRecorder
from terminal.models.values import RGB
from tests import http_test_assets, http_test_controls, http_test_preferences, storage_reads
from tests.e2e_replay.command_color_support import record_colors
from tests.provider_graph import ProviderGraph

SESSION = SessionId("00000000-0000-4000-8000-000000000033")
COMMAND_COUNT = 2
START = {"hook_event_name": "SessionStart"}
PROMPT = {"hook_event_name": "UserPromptSubmit", "promptId": "one", "prompt": "Check the files"}
STOP = {"hook_event_name": "Stop", "promptId": "one", "reason": "end_turn", "last_assistant_message": "Checked"}
TOOL = {"tool_name": "run_terminal_command", "tool_use_id": "first", "tool_input": {"command": "ls"}}
BEFORE = {**TOOL, "hook_event_name": "PreToolUse"}
AFTER = {**TOOL, "hook_event_name": "PostToolUse", "tool_response": {"exit_code": 0}}
PERMISSION = {"hook_event_name": "Notification", "notification_type": "permission_prompt", "promptId": "one"}
THINKING = ("thinking", "#c678dd")
PURPLE = ("working", "#c678dd")
BLUE = ("executing", "#61afef")
RED = ("awaiting_attention", "#e06c75")
GREEN = ("awaiting_response", "#98c379")


def _replay(*steps: tuple[Mapping[str, object], tuple[str, str] | None]) -> ProviderGraph:
    graph = ProviderGraph()
    tabs = record_colors(graph)
    with http_test_assets.running_server(graph) as server:
        for index, (hook, expected) in enumerate(steps):
            timestamp = f"2026-12-15T16:22:{index:02d}Z"
            payload = {"session_id": SESSION, "timestamp": timestamp, "cwd": "/work", **hook}
            status, _ = http_test_preferences.post_hook(server, "grok", json.dumps(payload).encode())
            assert status == HTTPStatus.OK
            graph.provider("hook_recorder", OrderedHookRecorder).flush()
            graph.provider("interpreter", Interpreter).translation.translate()
            graph.reaction_loop.tick()
            if expected:
                state = http_test_controls.get(server, f"/sessionData/{SESSION}").body.json
                assert state["actors"][0]["status"] == expected[0], hook
                assert tabs.painted[-1][1] == RGB.from_hex(expected[1]), hook
    return graph


# Harness limit: grok only. Grok keeps the prompt ID when a Stop hook requests more work.
def test_work_after_stop_returns_to_green() -> None:
    """Keep the two replies and close the work that started without a new prompt."""
    final = {**STOP, "stop_hook_active": True, "last_assistant_message": "Saved"}
    graph = _replay(
        (START, None), (PROMPT, THINKING), (STOP, GREEN),
        ({"hook_event_name": "PreToolUse", "tool_name": "read_file"}, THINKING),
        (BEFORE, BLUE), (PERMISSION, RED), (AFTER, PURPLE), (final, GREEN), (final, GREEN),
    )
    events = storage_reads.page_from(graph.canonical_events, 0, storage_reads.MAX_PAGE)
    starts = [event.turn_id for event in events if isinstance(event.payload, TurnStarted)]
    ends = [event.turn_id for event in events if isinstance(event.payload, TurnFinished)]
    assert starts == ends
    original, follow_up = starts
    assert original != follow_up
    first_end = next(index for index, event in enumerate(events) if isinstance(event.payload, TurnFinished))
    assert {event.turn_id for event in events[first_end + 1:]} == {follow_up}
    messages = [event.payload for event in events if isinstance(event.payload, MessageCreated)]
    assert len({message.message_id for message in messages}) == len(messages)
    assert [content_text(message.content) for message in messages] == ["Check the files", "Checked", "Saved"]


# Harness limit: grok only. The permission notice has no tool ID.
def test_parallel_command_cannot_answer_a_permission() -> None:
    """Keep red until the command that needs permission returns."""
    _replay(
        (START, None), (PROMPT, THINKING), (BEFORE, BLUE), (PERMISSION, RED),
        ({**BEFORE, "tool_use_id": "second"}, RED), ({**AFTER, "tool_use_id": "second"}, RED),
        (AFTER, PURPLE), (STOP, GREEN),
    )


def test_wait_for_background_shell_turns_blue_again() -> None:
    """Check the wait after another command finishes in the same turn."""
    command = {"tool_name": "Shell", "tool_use_id": "job", "tool_input": {"command": "sleep 30", "block_until_ms": "0"}}
    background = {"type": "BackgroundTaskStarted", "task_id": "197809"}
    wait = {
        "tool_name": "AwaitShell",
        "tool_use_id": "wait",
        "tool_input": {"shell_id": "197809", "block_until_ms": "600000"},
    }
    graph = _replay(
        (START, None), (PROMPT, THINKING),
        ({**command, "hook_event_name": "PreToolUse"}, BLUE),
        ({**command, "hook_event_name": "PostToolUse", "tool_response": background}, BLUE),
        (BEFORE, BLUE), (AFTER, PURPLE),
        ({**wait, "hook_event_name": "PreToolUse"}, BLUE),
        ({**wait, "hook_event_name": "PostToolUse", "tool_response": {"success": {}}}, PURPLE),
    )
    state = graph.session_data.read(SESSION)
    assert state is not None
    assert state.actors[0].statistics.shell_command_count == COMMAND_COUNT
    assert state.actors[0].background.running_shell_ids == ("job",)


def test_parallel_shell_waits_end_independently() -> None:
    """Keep the other wait blue after a failure and clear it on cancellation."""
    wait = {"tool_name": "AwaitShell", "tool_use_id": "one", "tool_input": {"shell_id": "12"}}
    another = {**wait, "tool_use_id": "two", "tool_input": {"shell_id": "34"}}
    _replay(
        (START, None), (PROMPT, THINKING),
        ({**wait, "hook_event_name": "PreToolUse"}, BLUE),
        ({**another, "hook_event_name": "PreToolUse"}, BLUE),
        (BEFORE, BLUE), (PERMISSION, RED), (AFTER, BLUE),
        ({**wait, "hook_event_name": "PostToolUseFailure", "error": "timeout"}, BLUE),
        ({**another, "hook_event_name": "PostToolUse"}, PURPLE),
        ({**wait, "tool_use_id": "retry", "hook_event_name": "PreToolUse"}, BLUE),
        ({"hook_event_name": "StopCancelled", "promptId": "one"}, GREEN),
        ({**PROMPT, "promptId": "two"}, THINKING),
    )
