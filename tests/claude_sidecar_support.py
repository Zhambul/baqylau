# Copyright (c) 2026 Zhambyl Yermagambet
"""Write a Claude lead transcript and its subagent files for the sidecar tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import ids as domain_ids

if TYPE_CHECKING:
    from pathlib import Path

ENCODING = "utf-8"
PROJECT = "projects/workspace"
SESSION_ID = "11111111-2222-3333-4444-555555555555"
LEAD_ACTOR_ID = domain_ids.ActorId(f"{SESSION_ID}:lead")
REFUSED_ACTOR = "abad"
GOOD_ACTOR = "agood"
# The sidecar model forbids an unknown key, so it refuses this sidecar.
REFUSED_META = '{"agentType":"general-purpose","description":"Look","aNewClaudeCodeKey":true}'
GOOD_META = '{"agentType":"general-purpose","description":"Other"}'
REFUSED_TEAMMATE_META = (
    '{"agentType":"general-purpose","name":"builder","taskKind":"in_process_teammate","aNewClaudeCodeKey":true}'
)
CHILD_PROMPT = '{"type":"user","uuid":"child","isSidechain":true,"message":{"role":"user","content":"Look"}}\n'


def write_lead(directory: Path, content: str) -> Path:
    """Write the lead transcript.

    Returns:
        The lead transcript path.

    """
    lead = directory / PROJECT / f"{SESSION_ID}.jsonl"
    lead.parent.mkdir(parents=True, exist_ok=True)
    lead.write_text(content, encoding=ENCODING)
    return lead


def write_child(directory: Path, actor: str, content: str, meta: str) -> Path:
    """Write the transcript and the sidecar of one subagent.

    Returns:
        The subagent transcript path.

    """
    subagents = directory / PROJECT / SESSION_ID / "subagents"
    subagents.mkdir(parents=True, exist_ok=True)
    (subagents / f"agent-{actor}.meta.json").write_text(meta, encoding=ENCODING)
    child_path = subagents / f"agent-{actor}.jsonl"
    child_path.write_text(content, encoding=ENCODING)
    return child_path
