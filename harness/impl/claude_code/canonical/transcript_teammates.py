# Copyright (c) 2026 Zhambyl Yermagambet
"""Read teammate metadata near Claude transcripts."""

from pathlib import Path

from pydantic import ValidationError

from harness.impl.claude_code.canonical import records
from harness.impl.claude_code.ids import ClaudeCodeActorId

AGENT_SUBDIR = "subagents"
TEXT_ENCODING = "utf-8"
TEAMMATE_TASK_KIND = "in_process_teammate"


def teammate_meta(path: str, actor_id: ClaudeCodeActorId) -> records.AgentMetaFile:
    """Read the sidecar for one native teammate actor.

    Returns:
        The agent meta file.

    """
    metadata_path = _metadata_directory(path) / f"agent-{actor_id}.meta.json"
    try:
        with metadata_path.open(encoding=TEXT_ENCODING) as source:
            return records.AgentMetaFile.model_validate_json(source.read())
    except OSError:
        return records.AgentMetaFile()


def teammate_actor_id(path: str, teammate_name: str) -> ClaudeCodeActorId | None:
    """Resolve Claude's short teammate name to its transcript actor id.

    A name can come again: a later teammate can take the name of a teammate
    that stopped, and a background agent can have the same name. Only
    teammates count, and the newest one owns the name. A source reads this
    value, so it must not raise: an error stops the whole transcript.

    Returns:
        The claude code actor id, or None when no teammate has the name.

    """
    if not teammate_name:
        return None
    matches = [
        match
        for metadata_path in _metadata_directory(path).glob("agent-*.meta.json")
        if (match := _teammate_metadata_match(metadata_path, teammate_name)) is not None
    ]
    if not matches:
        return None
    return max(matches)[1]


def _metadata_directory(path: str) -> Path:
    """Return the folder of the agent sidecars of a session.

    A teammate's own transcript is in that folder, next to the sidecars.

    Returns:
        The sidecar folder.

    """
    transcript_path = Path(path)
    if transcript_path.parent.name == AGENT_SUBDIR:
        return transcript_path.parent
    return Path(path.removesuffix(".jsonl")) / AGENT_SUBDIR


def _teammate_metadata_match(
    metadata_path: Path,
    teammate_name: str,
) -> tuple[int, ClaudeCodeActorId] | None:
    metadata = _teammate_metadata(metadata_path)
    if metadata is None or metadata.name != teammate_name:
        return None
    actor_text = metadata_path.name.removeprefix("agent-").removesuffix(".meta.json")
    try:
        modified = metadata_path.stat().st_mtime_ns
    except OSError:
        return None
    return (modified, ClaudeCodeActorId(actor_text)) if actor_text else None


def _teammate_metadata(metadata_path: Path) -> records.AgentMetaFile | None:
    try:
        with metadata_path.open(encoding=TEXT_ENCODING) as source:
            metadata = records.AgentMetaFile.model_validate_json(source.read())
    except (OSError, ValidationError):
        return None
    return metadata if metadata.task_kind == TEAMMATE_TASK_KIND else None
