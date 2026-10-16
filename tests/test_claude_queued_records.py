# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the user records of Claude Code 2.1.299 and 2.1.301 that the strict model refused.

A queued message from another session and a joined background notice each have
new keys. Each refused record was a failed translation, so its fact was lost.
"""

from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event
from tests.plugin_tests.support_values import JsonValue

FAILED = "translation_failed"
# The notice that a child transcript got from a live e2e run (2026-10-16).
JOINED_NOTICE = (
    "[SYSTEM NOTIFICATION - NOT USER INPUT]\nThis is an automated background-task event.\n\n"
    "<task-notification>\n<task-id>bytz34prn</task-id>\n"
    "<tool-use-id>toolu_01AT2uqk3jS1WjJvTuU6e76L</tool-use-id>\n<status>completed</status>\n"
    '<summary>Background command "sleep 3" completed (exit code 0)</summary>\n</task-notification>'
)


def test_a_message_from_another_session_is_read() -> None:
    """Read the record of a message that another session queued."""
    record = _user_record("Another session sent a message.", {"queueSkipSlashCommands": True})

    assert ClaudeCanonicalTranslator().translate(record).decision != FAILED


def test_a_joined_background_notice_is_read() -> None:
    """Read a joined notice, with its new header before the notice."""
    record = _user_record(JOINED_NOTICE, {
        "isMeta": True,
        "origin": {"kind": "task-notification", "producer": "session-task"},
        "joinedNoticeLengths": [474],
        "joinedNoticeOwn": [True],
        "joinedNoticeRunIds": ["0mvb35cr8-2fea3d9c"],
    })

    assert ClaudeCanonicalTranslator().translate(record).decision != FAILED


def _user_record(content: str, keys: dict[str, JsonValue]) -> RawEvent:
    document: dict[str, JsonValue] = {"type": "user", "message": {"role": "user", "content": content}, **keys}
    return raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="claude-2-1-301")
