# Copyright (c) 2026 Zhambyl Yermagambet
"""Resolve the teammate name of an idle notice from the lead transcript."""

from harness.impl.claude_code.canonical.transcript_assignment_scan import (
    TEXT_ENCODING,
    _binary_lines,
    _single_tool_result,
)
from harness.impl.claude_code.canonical.transcript_teammates import teammate_actor_id
from harness.impl.claude_code.ids import ClaudeCodeActorId

TEAMMATE_SPAWNED = "teammate_spawned"
TEAMMATE_SPAWNED_BYTES = TEAMMATE_SPAWNED.encode(TEXT_ENCODING)


def idle_teammate_actor_id(path: str, notice_position: str, teammate_name: str) -> ClaudeCodeActorId:
    """Resolve the teammate name of an idle notice in the lead transcript.

    An idle notice names only the teammate name. A later teammate can take
    the name of a teammate that stopped, so the notice comes from the last
    teammate with that name that the lead started before the notice. An
    older Claude Code names no agent in its spawn result; then the sidecar
    with the name tells the teammate.

    Returns:
        The native actor id of the teammate, or the name when nothing resolves it.

    """
    return (
        _spawned_teammate_before(path, notice_position, teammate_name)
        or teammate_actor_id(path, teammate_name)
        or ClaudeCodeActorId(teammate_name)
    )


def _spawned_teammate_before(path: str, before_position: str, teammate_name: str) -> ClaudeCodeActorId | None:
    try:
        end_position = int(before_position)
    except ValueError:
        return None
    spawned = None
    if teammate_name:
        for line in _binary_lines(path, end_position):
            spawned = _spawned_teammate(line, teammate_name) or spawned
    return spawned


def _spawned_teammate(line: bytes, teammate_name: str) -> ClaudeCodeActorId | None:
    """Read the agent of a spawn result for a teammate name.

    Only a spawn result that names its agent counts.

    Returns:
        The agent, or None for another line.

    """
    if TEAMMATE_SPAWNED_BYTES not in line or teammate_name.encode(TEXT_ENCODING) not in line:
        return None
    result = _single_tool_result(line)
    response = None if result is None else result.response
    if response is None or response.status != TEAMMATE_SPAWNED or response.name != teammate_name:
        return None
    return ClaudeCodeActorId(response.external_agent_id) if response.external_agent_id else None
