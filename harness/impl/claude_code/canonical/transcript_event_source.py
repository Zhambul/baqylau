# Copyright (c) 2026 Zhambyl Yermagambet
"""Read Claude Code transcript events."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from pydantic import ValidationError

from domain import ids as domain_ids
from harness import contract as harness_contract, file_tail
from harness.impl.claude_code import agent_sidecar, ids as claude_ids
from harness.impl.claude_code.canonical import fork_history, transcript, transcript_sources
from harness.models import raw_events as raw_event_models

HARNESS = domain_ids.HarnessName("claude_code")
TEXT_ENCODING = "utf-8"
LEAD_TRANSCRIPT_SOURCE = "transcript"
# A line of a fork transcript that copies the parent's history.
FORK_COPY_SOURCE = "child_replay"
TRANSCRIPT_SUFFIX = ".jsonl"


class ClaudeTranscriptRawEventSource(harness_contract.HarnessRawEventSource):
    """Read one transcript file as complete lines."""

    event_batch_size = 100

    def __init__(
        self,
        raw_event_source_context: raw_event_models.RawEventSourceContext,
        actor_role: str | None = None,
        spawn_call_id: claude_ids.ClaudeCodeCallId | None = None,
    ) -> None:
        """Initialize the transcript source.

        A fork names the call that spawned it, so that the copy of its
        parent's history is read as a copy.
        """
        self.context = raw_event_source_context
        self.actor_role = actor_role
        self.source_path = os.path.realpath(raw_event_source_context.source_reference)
        self.tail = file_tail.CompleteLineTail(self.source_path)
        self.fork_history = (
            None if spawn_call_id is None else fork_history.ForkHistory(self.source_path, spawn_call_id)
        )
        source_hash = hashlib.sha256(self.source_path.encode(TEXT_ENCODING)).hexdigest()
        self.source_identity = f"claude_code:transcript:{source_hash}"

    def watch_paths(self) -> tuple[str, ...]:
        """List the transcript file.

        Returns:
            The transcript path.

        """
        return (self.source_path,)

    def read(self, after_position: str | None) -> tuple[raw_event_models.RawEvent, ...]:
        """Return read.

        Returns:
            Read.

        """
        raw_events: list[raw_event_models.RawEvent] = []
        for line in self.tail.read(after_position, self.event_batch_size):
            contexts = self._actor_contexts(line)
            for index, actor_context in enumerate(contexts):
                raw_events.append(self._raw_event(line, actor_context, index, len(contexts)))
        return tuple(raw_events)

    def _raw_event(
        self,
        line: file_tail.CompleteLine,
        actor_context: transcript_sources.ActorContext,
        context_index: int,
        context_count: int,
    ) -> raw_event_models.RawEvent:
        identity_suffix = f":idle:{context_index}" if context_count > 1 else ""
        return raw_event_models.RawEvent(
            raw_event_id=domain_ids.RawEventId(
                f"{self.source_identity}:{line.position}{identity_suffix}",
            ),
            harness=HARNESS,
            source_type=_source_type(self.actor_role, self.fork_history, line.position),
            source_name=self.source_path,
            source_position=str(line.position),
            session_id=self.context.session_id,
            actor_id=actor_context.actor_id,
            parent_actor_id=actor_context.parent_actor_id,
            observed_at=time.time(),
            encoding="jsonl",
            payload=line.content,
            source_identity=self.source_identity,
        )

    def _actor_contexts(self, line: file_tail.CompleteLine) -> tuple[transcript_sources.ActorContext, ...]:
        try:
            record = transcript.parse_line(line.content.decode(TEXT_ENCODING))
        except (UnicodeDecodeError, ValidationError):
            record = None
        if isinstance(record, transcript.TeammateIdleTranscriptRecord):
            contexts = []
            for notification in record.notifications:
                # The translation resolves the name in the same way, so the
                # raw event and its translation agree on the teammate.
                native_actor_id = transcript.idle_teammate_actor_id(
                    self.source_path,
                    str(line.position),
                    notification.from_,
                )
                context = transcript_sources.ActorContext(
                    claude_ids.actor_id_from_claude_code(native_actor_id),
                    self.context.lead_actor_id,
                )
                if context not in contexts:
                    contexts.append(context)
            if contexts:
                return tuple(contexts)
        return (self._actor_context(line, record),)

    def _actor_context(
        self,
        line: file_tail.CompleteLine,
        record: transcript.TranscriptRecord | None,
    ) -> transcript_sources.ActorContext:
        if isinstance(record, transcript.TeamMessageTranscriptRecord):
            return transcript_sources.team_message_context(record, self.context, self.source_path)
        if isinstance(record, transcript.ActorAssignmentFinishedTranscriptRecord) and record.actor_id:
            return transcript_sources.ActorContext(
                claude_ids.actor_id_from_claude_code(record.actor_id),
                self.context.lead_actor_id,
            )
        if isinstance(record, transcript.BackgroundCommandCompletedTranscriptRecord):
            owner = self._child_tool_owner(record.operation_id, line.position)
            if owner is not None:
                return transcript_sources.ActorContext(owner, self.context.lead_actor_id)
        return transcript_sources.ActorContext(
            self.context.actor_id,
            self.context.parent_actor_id,
        )

    def _child_tool_owner(
        self,
        call_id: claude_ids.ClaudeCodeCallId,
        notice_position: int,
    ) -> domain_ids.ActorId | None:
        """Return the only child that made a tool call.

        A line with several owners stays with the lead, and its translation
        gives the verdict for that one line. An error here would stop the
        whole lead transcript, because the source reads the same line again
        on each pass.

        A native call id is unique. When the lead made the call before the
        notice, no child made it, so the search of the child transcripts does
        not occur. A fork has a copy of the call, but the copy is not work of
        the fork.

        Returns:
            The child actor ID, if exactly one child made the call.

        """
        if not call_id or self.context.parent_actor_id is not None:
            return None
        if transcript_sources.tool_call_before(self.source_path, call_id, notice_position):
            return None
        transcript_base = self.source_path.removesuffix(TRANSCRIPT_SUFFIX)
        child_directory = Path(transcript_base) / transcript.AGENT_SUBDIR
        owners: list[domain_ids.ActorId] = []
        for child_path in sorted(child_directory.glob("agent-*.jsonl")):
            actor_id = transcript_sources.child_actor_id(child_path)
            if actor_id is not None and _made_tool_call(self.context.source_reference, child_path, actor_id, call_id):
                owners.append(actor_id)
        return owners[0] if len(owners) == 1 else None


def _made_tool_call(
    source_reference: str,
    child_path: Path,
    actor_id: domain_ids.ActorId,
    call_id: claude_ids.ClaudeCodeCallId,
) -> bool:
    # A fork's copy of its parent's history has the parent's calls too.
    position = transcript_sources.tool_call_position(child_path, call_id)
    if position is None:
        return False
    # The child wrote the call after it started, and Claude Code writes the
    # sidecar when the child starts. So a wait for the sidecar gives nothing.
    meta = agent_sidecar.agent_meta(source_reference, actor_id, wait=False)
    if meta is None:
        # The model refuses the meta file, so the owner is not known. The
        # line stays with the lead.
        return False
    spawn_call_id = fork_history.spawn_call_id(meta)
    if spawn_call_id is None:
        return True
    return not fork_history.ForkHistory(str(child_path), spawn_call_id).copied(position)


def _source_type(actor_role: str | None, history: fork_history.ForkHistory | None, line_position: int) -> str:
    if history is not None and history.copied(line_position):
        return FORK_COPY_SOURCE
    return f"{actor_role}_transcript" if actor_role else LEAD_TRANSCRIPT_SOURCE
