# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.331 keys that the strict models refused.

Claude Code 2.1.331 adds `rowSource` to each user record (corpus: "recorded"
for a prompt, "local" for a local command or a skill body, "harness", "hook")
and to the queued command attachment of a task notice (corpus: "recorded").
It adds `hookText` and `hookTextLead` to the feedback of a Stop hook, and
`modelNotNamed` to the sidecar of a subagent. The strict models refused the
keys, so the dashboard did not show the prompts, the subagents stayed unread,
and the close control failed with 500 (e2e, 2026-11-24: 300 records and 69
sidecars; live, 2026-11-24: session e17b5d08).

Some 2.1.331 sessions also add `turnPromptId` to a typed prompt, with the same
id as `promptId`. The e2e did not write it. The refused prompt gave no user
message, so the dashboard kept the sent text as pending (live, 2026-11-24:
8 prompts in 5 sessions, for example 4751ebe1).
"""

import json
from dataclasses import replace

import pytest

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from domain.messaging import MessageRole
from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_documents import AgentMetaFile
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

SHOWN_PROMPT = TextContent("Reply only with the word ready.", MediaType.TEXT_PLAIN)
# The keys of an e2e Claude Code 2.1.331 prompt record.
PROMPT = """
{"parentUuid": null, "isSidechain": false, "promptId": "5b1e0f55-7d2c-4a8e-9a43-0f6f3c3b8e11",
 "type": "user", "message": {"role": "user", "content": "Reply only with the word ready."},
 "rowSource": "recorded", "uuid": "9d2f6a43-1c7e-4b0a-8f5e-2a6b7c8d9e01",
 "timestamp": "2026-11-23T21:50:02.114Z", "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "22eec9fb-4d62-4238-a0c8-5ae5fe32b415", "version": "2.1.331", "gitBranch": "main"}
"""
SHOWN_TYPED_PROMPT = TextContent("ok do it", MediaType.TEXT_PLAIN)
# The keys of a live Claude Code 2.1.331 typed prompt record.
TYPED_PROMPT = """
{"parentUuid": "b0c4a1d2-6e3f-4a5b-9c8d-7e6f5a4b3c2d", "isSidechain": false,
 "promptId": "4a021c6a-29ad-440a-8d0a-4c6af07bd3d4", "turnPromptId": "4a021c6a-29ad-440a-8d0a-4c6af07bd3d4",
 "type": "user", "message": {"role": "user", "content": "ok do it"},
 "uuid": "fe33197c-f458-4b59-8834-d416c3f632ab", "timestamp": "2026-11-24T02:35:06.652Z",
 "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "4751ebe1-c4ad-4644-a1dc-de36e851a139", "version": "2.1.331", "gitBranch": "main"}
"""
SHOWN_HOOK_TEXT = TextContent("Stop hook feedback:\nReply only with DONE.", MediaType.TEXT_PLAIN)
# The keys of an e2e Claude Code 2.1.331 Stop hook feedback record, with a short text.
HOOK_FEEDBACK = r"""
{"parentUuid": "3150a000-7559-4d2b-b43f-6d04e30cf9c4", "isSidechain": false,
 "promptId": "741bc62e-880a-4aca-bbc3-ecf8424866a2", "type": "user",
 "message": {"role": "user", "content": "Stop hook feedback:\nReply only with DONE."},
 "isMeta": true, "rowSource": "hook", "hookText": true,
 "hookTextLead": "The text below is the output of a hook, not a message from the user.",
 "uuid": "de1f821d-af4b-4299-b08a-a3176204f5b1", "timestamp": "2026-11-23T21:59:52.369Z",
 "sessionId": "22eec9fb-4d62-4238-a0c8-5ae5fe32b415", "version": "2.1.331"}
"""
SHOWN_SKILL_TEXT = TextContent(
    "Base directory for this skill: /repo/.claude/skills/release\n\n# release",
    MediaType.TEXT_PLAIN,
)
# The keys of a live Claude Code 2.1.331 skill body record, with a short text.
SKILL_BODY = r"""
{"parentUuid": "a26565fb-1f37-4b7b-abd8-537640e5e6d3", "isSidechain": false,
 "promptId": "3d602a3c-5823-40f4-b95f-88c11b1f7d58", "type": "user",
 "message": {"role": "user", "content": [{"type": "text",
   "text": "Base directory for this skill: /repo/.claude/skills/release\n\n# release"}]},
 "isMeta": true, "turnCompanion": true, "uuid": "1847fec9-0278-41e3-bd99-fd66785d0a3c",
 "timestamp": "2026-11-23T21:41:13.870Z", "rowSource": "local", "userType": "external",
 "entrypoint": "cli", "cwd": "/repo", "sessionId": "e17b5d08-bb89-46ae-858f-a1fabf19920c",
 "version": "2.1.331", "gitBranch": "main"}
"""
# The keys of a live Claude Code 2.1.331 queued task notice, with a short notice.
NOTICE = r"""
{"parentUuid": "01815d95-250f-4f19-b3bc-7aa2c2a116ff", "isSidechain": false, "type": "attachment",
 "uuid": "a357008e-f692-490f-8156-f98d7f256bdf", "timestamp": "2026-11-23T21:41:24.487Z",
 "attachment": {"type": "queued_command",
   "prompt": "<task-notification>\n<task-id>b2fd52nab</task-id>\n<status>completed</status>\n</task-notification>",
   "source_uuid": "469a04a3-7828-4afc-ba3d-ef9fa95e5a43", "delivery_id": "32677bff-09c7-4af5-a441-4666cbcebfec",
   "commandMode": "task-notification", "origin": {"kind": "task-notification", "producer": "session-task"},
   "rowSource": "recorded", "runId": "0mwtsj3os-a1f881a8", "timestamp": "2026-11-23T21:41:24.487Z"},
 "rendered": [{"content": "<system-reminder>\n<task-notification>completed</task-notification>"}]}
"""
# The keys of an e2e Claude Code 2.1.331 subagent sidecar.
SIDECAR = """
{"agentType": "general-purpose", "isBuiltIn": true, "launchedWithDefaults": true,
 "description": "e2e_restart_work", "toolUseId": "toolu_01X1dKqvaxB5dyiVCt3mMcuF", "spawnDepth": 1,
 "requestShape": "background", "requestNonInteractive": true, "model": "claude-haiku-5-5",
 "modelNotNamed": true, "pickedEffortModel": "claude-haiku-5-5", "finished": true}
"""


@pytest.mark.parametrize(
    ("line", "shown"),
    [(PROMPT, SHOWN_PROMPT), (TYPED_PROMPT, SHOWN_TYPED_PROMPT)],
    ids=["row-source", "turn-prompt-id"],
)
def test_the_prompt_shows_as_a_user_message(line: str, shown: TextContent) -> None:
    """Show a 2.1.331 prompt with `rowSource` or `turnPromptId` as a user message."""
    assert _shown_messages(line) == [(MessageRole.USER, shown)]


def test_the_stop_hook_feedback_shows() -> None:
    """Show 2.1.331 Stop hook feedback with `hookText` as a system message."""
    assert _shown_messages(HOOK_FEEDBACK) == [(MessageRole.SYSTEM, SHOWN_HOOK_TEXT)]


def test_the_skill_body_shows_as_a_system_message() -> None:
    """Show a 2.1.331 skill body with `rowSource` as a system message."""
    assert _shown_messages(SKILL_BODY) == [(MessageRole.SYSTEM, SHOWN_SKILL_TEXT)]


def test_the_queued_task_notice_has_no_fact() -> None:
    """Translate a 2.1.331 queued task notice as a record with no fact, as before."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(NOTICE))

    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def test_a_sidecar_with_no_named_model_is_read() -> None:
    """Read a 2.1.331 subagent sidecar with `modelNotNamed`."""
    sidecar = AgentMetaFile.model_validate_json(SIDECAR)

    assert sidecar.description == "e2e_restart_work"


def _shown_messages(line: str) -> list[tuple[MessageRole, object]]:
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(line))
    return [(created.payload.role, created.payload.content) for created in payloads(translation, MessageCreated)]


def _transcript_event(line: str) -> RawEvent:
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-0"),
        source_position="0",
    )
