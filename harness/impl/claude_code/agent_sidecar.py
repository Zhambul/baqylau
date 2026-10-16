# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the meta.json sidecar of a Claude Code subagent.

A subagent's sidecar is beside its transcript, in
<Claude Code session id>/subagents/agent-<id>.meta.json. All readers of a
sidecar use this module: the source catalog, the lead source, the hook
observation, the teammate scan and the child translation.
"""

import time
from pathlib import Path

from pydantic import ValidationError

from audit import record as audit_floor
from audit.failures import CoalescingFailureRecorder, FailureContext
from domain.ids import ActorId
from harness.impl.claude_code import ids as claude_ids
from harness.impl.claude_code.canonical import records

METADATA_READ_ATTEMPTS = 6
METADATA_RETRY_SECONDS = 0.05
SIDECAR_REFUSED = "agent sidecar refused"
# A refused sidecar stays refused until the model changes, and each source
# pass reads it again. The audit gets the first refusal, and then one counted
# row each minute.
_SIDECAR_REFUSALS = CoalescingFailureRecorder(audit_floor, "claude_code")


def agent_meta(
    tpath: str,
    agent_id: ActorId,
    *,
    wait: bool = True,
) -> records.AgentMetaFile | None:
    """Return the meta of one subagent of a transcript.

    Returns:
        The result of `sidecar_meta` for the subagent's sidecar.

    """
    base = tpath.removesuffix(".jsonl")
    return sidecar_meta(Path(base) / "subagents" / f"agent-{agent_id}.meta.json", wait=wait)


def sidecar_meta(metadata_path: Path, *, wait: bool = True) -> records.AgentMetaFile | None:
    """Read the meta.json sidecar of one subagent.

    All reads of a sidecar use this function. The sidecar can come a short
        time after the subagent starts, so the read tries again for a short
        time. Carries `customAgentType` — the DEFINITION's name, which for a
        teammate differs from its short display type (agentType "container" vs
        def "task-container") — and its configured `model`.

        With `wait=False`, the read occurs one time. Claude Code writes the
        sidecar after the SubagentStart hook returns, so a wait in the hook
        only holds the hook.

        The model forbids an unknown field, and a new Claude Code can add one.
        A refused sidecar goes to the audit, and the read gives no meta. The
        caller keeps the failure with this one subagent, so that the lead and
        the other subagents of the session continue.

    Returns:
        The agent meta, an empty agent meta when the sidecar does not come,
        or None when the model refuses the sidecar.

    """
    try:
        return _wait_for_agent_meta(metadata_path, wait=wait)
    except ValidationError:
        _SIDECAR_REFUSALS.record(
            SIDECAR_REFUSED,
            FailureContext(
                # The sidecar is in <Claude Code session id>/subagents/.
                session_id=claude_ids.session_id_from_claude_code(
                    claude_ids.ClaudeCodeSessionId(metadata_path.parent.parent.name),
                ),
                source=str(metadata_path),
            ),
        )
        return None


def _wait_for_agent_meta(metadata_path: Path, *, wait: bool) -> records.AgentMetaFile:
    attempts = METADATA_READ_ATTEMPTS if wait else 1
    for attempt in range(1, attempts + 1):
        metadata, retry = _read_agent_meta(metadata_path)
        if metadata is not None:
            return metadata
        # No read comes after the last attempt, so a wait then gives nothing.
        if not retry or attempt == attempts:
            break
        time.sleep(METADATA_RETRY_SECONDS)
    return records.AgentMetaFile()


def _read_agent_meta(metadata_path: Path) -> tuple[records.AgentMetaFile | None, bool]:
    try:
        with metadata_path.open(encoding="utf-8") as source:
            return records.AgentMetaFile.model_validate_json(source.read()), False
    except FileNotFoundError:
        # A missing file can appear after the subagent starts.
        return None, True
    except ValidationError as error:
        # A partial JSON document can become valid after its writer finishes.
        if any(detail["type"] != "json_invalid" for detail in error.errors()):
            raise
        return None, True
    except OSError:
        # Permissions and missing mounts do not improve during a short retry.
        return None, False
