# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.306 subagent records of the live e2e scenarios.

A subagent of Claude Code 2.1.306 can end in about one second. Its
SubagentStop hook can then come before the first read of its transcript, and
the start that the transcript gives is the last fact. Before, that late start
made the finished subagent run again, so it did not show as finished. The
built-in web-fetch subagent also writes a new sidecar key, and the strict
sidecar model refused it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING

from domain import event_actor, ids as domain_ids
from harness.impl.claude_code.canonical import record_documents
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests import claude_sidecar_support as files
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from pathlib import Path

CHILD_START = "2026-10-21T08:46:48.012Z"
CHILD_PROMPT = json.dumps({
    "type": "user",
    "uuid": "f0b5d0a4-0c43-4c9b-9c55-6f1d3c0a7e21",
    "isSidechain": True,
    "agentId": files.GOOD_ACTOR,
    "timestamp": CHILD_START,
    "message": {"role": "user", "content": "Reply only with the word alpha."},
})


def test_child_start_has_its_first_record_time(tmp_path: Path) -> None:
    """Give the start of a child the time of the first record of its transcript."""
    child_path = files.write_child(tmp_path, files.GOOD_ACTOR, f"{CHILD_PROMPT}\n", files.GOOD_META)
    first_line = replace(
        raw_event(
            json.loads(CHILD_PROMPT),
            harness=CLAUDE_CODE_HARNESS,
            source_type="child_transcript",
            raw_event_id="late-child-start",
        ),
        source_name=str(child_path),
        source_position="0",
        actor_id=domain_ids.ActorId(files.GOOD_ACTOR),
        parent_actor_id=files.LEAD_ACTOR_ID,
    )

    translation = ClaudeCanonicalTranslator().translate(first_line)

    starts = payloads(translation, event_actor.ActorStarted)
    assert [start.occurred_at for start in starts] == [datetime.fromisoformat(CHILD_START).timestamp()]


def test_a_built_in_subagent_sidecar_is_read() -> None:
    """Read the sidecar of the built-in web-fetch subagent of Claude Code 2.1.306."""
    sidecar = record_documents.AgentMetaFile.model_validate({
        "agentType": "web-fetch",
        "isBuiltIn": True,
        "description": "Fetch example.com page",
        "toolUseId": "toolu_01S5GnQaTzUVMR9eK7g5mqH7",
        "spawnDepth": 1,
        "requestShape": "foreground",
        "requestNonInteractive": False,
        "finished": True,
    })

    assert sidecar.is_built_in is True
