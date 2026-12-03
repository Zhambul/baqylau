# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.336 reply key that the strict model refused.

Claude Code 2.1.336 adds `staysIfReplyIsCut` to a reply block (live: true, on
two empty thinking blocks). The strict model refused the key, so each record
was a failed translation (live, 2026-12-04: 2 records in session 339408f5).
The e2e did not write the key.
"""

import json
from dataclasses import replace

from domain.audit_records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

# The keys of a live Claude Code 2.1.336 thinking block, with no signature.
THINKING = r"""
{"parentUuid": "5d82e063-38c8-4b20-99a6-6f87c42b8d0e", "isSidechain": false,
 "message": {"model": "claude-opus-5-5", "id": "msg_011ChfSijiXfG3XzZtKe3s2a", "type": "message",
   "role": "assistant", "content": [{"type": "thinking", "thinking": "", "signature": ""}],
   "stop_reason": "tool_use"},
 "thinkingDurationMs": 1, "thinkingDisplay": "updates", "staysIfReplyIsCut": true, "apiBlockIndex": 1,
 "requestId": "req_011ChfSijiXfG3XzZtKe3s2a", "requestedModel": "claude-opus-5-5",
 "promptCacheRequested": "1h", "type": "assistant", "uuid": "436d9ed2-4f55-4292-8968-2c85e86c6cea",
 "timestamp": "2026-12-03T20:44:14.932Z", "effort": "medium", "madeBy": "model",
 "userType": "external", "entrypoint": "cli", "cwd": "/repo",
 "sessionId": "339408f5-24ed-4489-b8da-1a684ce310e2", "version": "2.1.336", "gitBranch": "main"}
"""


def test_a_thinking_block_that_stays_is_read() -> None:
    """Translate a 2.1.336 thinking block with `staysIfReplyIsCut`."""
    event = replace(
        raw_event(json.loads(THINKING), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="c0"),
        source_position="0",
    )

    translation = ClaudeCanonicalTranslator().translate(event)

    assert translation.decision is RecordedTranslationDecision.TRANSLATED
