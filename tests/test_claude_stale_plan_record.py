# Copyright (c) 2026 Zhambyl Yermagambet
"""Take the plan of a Claude Code plan proposal from its hook, not from the transcript.

Claude Code 2.1.330 writes the plan file of the time of the reply into the
`ExitPlanMode` record of the transcript (`wireToolInputs` shows that the model
sent no input). When the same reply first writes a new plan file, the record
has the old plan. The transcript record came before the PreToolUse hook, and
the first writer of a fact is kept, so the dashboard showed the old plan while
the dialog showed the new one (e2e, 2026-11-23:
test_browser_plan_cards_support_approval_and_discussion).
"""

import json
from dataclasses import replace

from domain.event_work import PlanProposed
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import payloads, raw_event
from tests.plugin_tests.support_values import text_of

CALL_ID = "toolu_01N8YwgPEpZR1ZrM13RJiSgS"
PLAN_FILE = "/work/home/plans/iterative-soaring-cocoa.md"
OLD_PLAN = "# Plan BROWSER-PLAN-APPROVE-731\n\n## Steps\n1. Reply only with `BROWSER_PLAN_APPROVED`.\n"
NEW_PLAN = "# Plan BROWSER-PLAN-DISCUSS-731\n\n## Steps\n1. Wait for the person to decide.\n"
# The keys of the live transcript record of the call, with a short usage and folder, and no caller.
TRANSCRIPT_CALL = json.dumps({
    "parentUuid": "5d8ddb1f-84a1-457d-8453-36cdf3fd73e7", "isSidechain": False,
    "message": {
        "model": "claude-sonnet-5-5", "id": "msg_011ChKoUuQRD8hAUMNF6H8BU", "type": "message", "role": "assistant",
        "content": [{
            "type": "tool_use", "id": CALL_ID, "name": "ExitPlanMode",
            "input": {"plan": OLD_PLAN, "planFilePath": PLAN_FILE},
        }],
        "container": None, "stop_reason": "tool_use", "stop_sequence": None, "stop_details": None,
        "usage": {"input_tokens": 2, "output_tokens": 300}, "diagnostics": None, "context_management": None,
    },
    "toolInputStreamMs": 16, "wireToolInputs": {CALL_ID: {}}, "apiBlockIndex": 2,
    "requestId": "req_011ChKoUuFz9VpnFiyj5DaEN", "type": "assistant", "uuid": "a317343d-4534-4ca9-a97a-952368b534df",
    "timestamp": "2026-11-23T11:44:36.766Z", "effort": "low", "perTurnEffort": "low", "madeBy": "model",
    "userType": "external", "entrypoint": "cli", "cwd": "/work/project", "sessionId": fixture.SESSION_ONE_ID,
    "version": "2.1.330", "gitBranch": "main", "slug": "iterative-soaring-cocoa",
})
# The keys of the live PreToolUse hook of the call, with a short folder.
HOOK_CALL = json.dumps({
    "session_id": fixture.SESSION_ONE_ID, "transcript_path": "/work/project/session.jsonl", "cwd": "/work/project",
    "prompt_id": "69ceb707-75bb-4601-8b92-c4c4ea1d418e", "permission_mode": "plan", "effort": {"level": "low"},
    "hook_event_name": "PreToolUse", "tool_name": "ExitPlanMode",
    "tool_input": {"plan": NEW_PLAN, "planFilePath": PLAN_FILE}, "tool_use_id": CALL_ID,
})


def test_the_hook_plan_wins_over_the_transcript() -> None:
    """Propose the plan of the hook when the transcript record of the call came first."""
    translator = ClaudeCanonicalTranslator()

    from_transcript = translator.translate(_event(TRANSCRIPT_CALL, "transcript"))
    from_hook = translator.translate(_event(HOOK_CALL, fixture.HOOK_SOURCE))

    assert payloads(from_transcript, PlanProposed) == []
    proposals = payloads(from_hook, PlanProposed)
    assert [text_of(proposed.payload.plan) for proposed in proposals] == [NEW_PLAN]


def _event(line: str, source_type: str) -> RawEvent:
    event = raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type=source_type, raw_event_id=source_type)
    return replace(event, source_position="1")
