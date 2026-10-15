# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the failure of a refused subagent sidecar with its one subagent.

The sidecar model forbids an unknown field, and a new Claude Code can add
one. Before, the refusal left each reader of the sidecar: the source catalog
skipped the whole session, the lead source stopped on a background notice of
the child, and the SubagentStart hook was answered with 400. Session f81afa20
lost about 90 replies that way.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import Mock

from domain import ids as domain_ids
from harness.impl.claude_code import agent_sidecar
from harness.impl.claude_code.canonical.sources import ClaudeRawEventSources, ClaudeTranscriptRawEventSource
from harness.impl.claude_code.hooks.gateway import ClaudeHookGateway
from harness.models import hooks, raw_events, session as session_models
from tests import claude_sidecar_support as files

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

BACKGROUND_CALL = (
    '{"type":"assistant","uuid":"background-call","isSidechain":true,"agentId":"abad","message":'
    '{"id":"response-one","role":"assistant","content":[{"type":"tool_use","id":"call-background",'
    '"name":"Bash","input":{"command":"sleep 5","run_in_background":true}}],"stop_reason":"tool_use"}}\n'
)
COMPLETION = (
    "<task-notification>\n<task-id>bshell</task-id>\n<tool-use-id>call-background</tool-use-id>\n"
    "<status>completed</status>\n<summary>Background command completed (exit code 0)</summary>\n"
    "</task-notification>"
)


def test_refused_child_keeps_other_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Build the lead and the good child, and record the refusal one time."""
    audit_error = Mock()
    monkeypatch.setattr("audit.record.error", audit_error)
    lead = files.write_lead(tmp_path, "")
    files.write_child(tmp_path, files.REFUSED_ACTOR, files.CHILD_PROMPT, files.REFUSED_META)
    files.write_child(tmp_path, files.GOOD_ACTOR, files.CHILD_PROMPT, files.GOOD_META)
    session = session_models.Session(
        session_id=domain_ids.SessionId(files.SESSION_ID),
        lead_actor_id=files.LEAD_ACTOR_ID,
        source_reference=str(lead),
        working_directory=tmp_path.as_posix(),
    )

    sources = ClaudeRawEventSources(tmp_path.as_posix()).for_session(session)
    agent_sidecar.agent_meta(str(lead), domain_ids.ActorId(files.REFUSED_ACTOR))

    transcripts = [source for source in sources if isinstance(source, ClaudeTranscriptRawEventSource)]
    assert [source.context.actor_id for source in transcripts] == [
        files.LEAD_ACTOR_ID,
        domain_ids.ActorId(files.GOOD_ACTOR),
    ]
    assert audit_error.call_count == 1
    assert audit_error.call_args.args[:2] == (files.SESSION_ID, "claude_code (agent sidecar refused)")


def test_lead_keeps_notice_of_refused_child(tmp_path: Path) -> None:
    """Read past the background notice whose call is in a refused child, and keep it with the lead."""
    files.write_child(tmp_path, files.REFUSED_ACTOR, BACKGROUND_CALL, files.REFUSED_META)
    completion = {
        "type": "queue-operation",
        "operation": "enqueue",
        "sessionId": files.SESSION_ID,
        "content": COMPLETION,
    }
    lead = files.write_lead(tmp_path, f"{json.dumps(completion)}\n")
    context = raw_events.RawEventSourceContext(
        session_id=domain_ids.SessionId(files.SESSION_ID),
        lead_actor_id=files.LEAD_ACTOR_ID,
        actor_id=files.LEAD_ACTOR_ID,
        parent_actor_id=None,
        source_reference=str(lead),
    )

    read = ClaudeTranscriptRawEventSource(context).read(None)

    assert [raw_event.actor_id for raw_event in read] == [files.LEAD_ACTOR_ID]


def test_refused_subagent_start_is_plain_hook(tmp_path: Path) -> None:
    """Record the hook, as a plain hook, when the model refuses its sidecar."""
    lead = files.write_lead(tmp_path, "")
    files.write_child(tmp_path, files.REFUSED_ACTOR, "", files.REFUSED_META)
    payload = json.dumps({
        "session_id": files.SESSION_ID,
        "transcript_path": str(lead),
        "cwd": str(tmp_path),
        "hook_event_name": "SubagentStart",
        "agent_id": files.REFUSED_ACTOR,
        "agent_type": "general-purpose",
    }).encode()

    response = ClaudeHookGateway().receive_hook(hooks.HarnessHookRequest(payload, None, None, None, None))

    assert [raw_event.source_type for raw_event in response.raw_events] == ["hook"]
