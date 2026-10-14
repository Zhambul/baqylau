# Copyright (c) 2026 Zhambyl Yermagambet
"""The PreToolUse hook does not change the permission decision of Claude Code."""

import json
from pathlib import Path

import pytest

from harness.impl.claude_code.hooks import gateway as claude_hooks
from harness.models.hooks import HarnessHookResponse
from tests.plugin_tests import support_hooks, vocabulary as fixture
from tests.plugin_tests.hook_common_support import encoded_json_document


def _pre_tool_use(tmp_path: Path, command: str, permission_mode: str | None) -> HarnessHookResponse:
    document = {
        fixture.SESSION_ID_FIELD: fixture.SESSION_ONE_ID,
        fixture.TRANSCRIPT_PATH: str(tmp_path / fixture.SESSION_ONE_JSONL_PATH),
        fixture.CWD_FIELD: str(tmp_path),
        fixture.HOOK_EVENT_NAME_FIELD: fixture.PRE_TOOL_USE_HOOK,
        fixture.HOOK_EVENT_ID_FIELD: "pre-command-one",
        fixture.TOOL_NAME_FIELD: fixture.BASH_TOOL,
        fixture.TOOL_USE_ID_FIELD: fixture.COMMAND_ONE,
        fixture.TOOL_INPUT_FIELD: {fixture.COMMAND_FIELD: command},
        fixture.PERMISSION_MODE_FIELD: permission_mode,
    }
    return claude_hooks.ClaudeHookGateway().receive_hook(
        support_hooks.hook_request(encoded_json_document(document)),
    )


@pytest.mark.parametrize("permission_mode", ["default", "acceptEdits", "plan", "auto", "dontAsk", None])
def test_command_keeps_the_permission_prompt(permission_mode: str | None, tmp_path: Path) -> None:
    """Send no reply to a foreground command in a mode that can ask the person.

    An observer must not change the permission decision of the harness.
    Before, the reply allowed each command, so Claude Code did not ask the
    person in `default` or `acceptEdits` mode. The output then comes from the
    transcript result.
    """
    response = _pre_tool_use(tmp_path, "rm -rf build", permission_mode)

    assert response.reply == b""
    assert [row.source_type for row in response.raw_events] == [fixture.HOOK_SOURCE]


def test_redirected_command_is_not_approved(tmp_path: Path) -> None:
    """Follow the files of a redirected command, and send no reply.

    The command writes the files itself, so it stays as it is. Before, the
    reply allowed the same command and skipped the permission prompt.
    """
    log_path = tmp_path / "build.log"

    response = _pre_tool_use(tmp_path, f"make > {log_path}", "default")

    directives = [row for row in response.raw_events if row.source_type == fixture.OUTPUT_LOCATION_ID]
    directive_documents = [json.loads(row.payload) for row in directives]
    assert response.reply == b""
    assert [document[fixture.SOURCE_PATH_FIELD] for document in directive_documents] == [str(log_path)]
