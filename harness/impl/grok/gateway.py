# Copyright (c) 2026 Zhambyl Yermagambet
"""Record the native Grok hook bytes."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import UUID

from pydantic import AliasPath, BaseModel, Field, TypeAdapter

from domain import ids
from harness.contract import HarnessHookGateway
from harness.impl.grok.definition import HARNESS
from harness.models.hooks import HarnessHookRequest, HarnessHookResponse
from harness.models.raw_events import RawEvent


class Hook(BaseModel):
    """Read the fields common to all Grok hooks."""

    session_id: UUID
    hook_event_name: str
    timestamp: datetime
    cwd: str
    reason: str | None = None
    subagent_type: str | None = Field(None, alias="subagentType")

    child: UUID | None = Field(None, alias="subagentId")
    description: str | None = None
    transcript_path: Path | None = None

    @property
    def position(self) -> str:
        """The native time and event type identify one delivery."""
        timestamp = self.timestamp.isoformat()
        return f"{timestamp}:{self.hook_event_name}"


class Status(BaseModel):
    """Select only context counts from a status line update."""

    session_id: UUID
    cwd: str
    used_tokens: int | None = Field(None, validation_alias=AliasPath("context_window", "context_tokens"))
    window_tokens: int | None = Field(None, validation_alias=AliasPath("context_window", "context_window_size"))
    hook_event_name: Literal["SessionStatus"] = "SessionStatus"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


_DELIVERY: TypeAdapter[Hook | Status] = TypeAdapter(Hook | Status)


@dataclass
class GrokHooks(HarnessHookGateway):
    """Register the session directory from a validated session UUID."""

    directory: Path

    counts: dict[UUID, tuple[int, int]] = field(default_factory=dict)
    parents: dict[UUID, UUID] = field(default_factory=dict)

    pending: dict[UUID, HarnessHookRequest] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)

    def receive_hook(self, harness_hook_request: HarnessHookRequest) -> HarnessHookResponse:
        """Keep the original delivery for replay.

        Returns:
            The hook and an empty reply.

        """
        with self.lock:
            deliveries = self._receive(harness_hook_request)
        return HarnessHookResponse(deliveries, b"")

    def _receive(self, request: HarnessHookRequest) -> tuple[RawEvent, ...]:
        record = _DELIVERY.validate_json(request.payload)
        if isinstance(record, Status):
            return self._status(record, request)
        if record.hook_event_name == "SessionEnd":
            self.counts.pop(record.session_id, None)
        root = self._root(record)
        if root is None:
            # Parallel launches can deliver the first prompt before SubagentStart.
            if record.hook_event_name == "UserPromptSubmit":
                self.pending[record.session_id] = request
            return ()
        event = self._delivery(root, record, request)
        if record.hook_event_name == "SubagentStart" and record.child:
            waiting = self.pending.pop(record.child, None)
            if waiting:
                return event, self._delivery(root, Hook.model_validate_json(waiting.payload), waiting)
        return (event,)

    def _status(self, status: Status, request: HarnessHookRequest) -> tuple[RawEvent, ...]:
        if status.used_tokens is None or not status.window_tokens:
            return ()
        counts = status.used_tokens, status.window_tokens
        if self.counts.get(status.session_id) == counts:
            return ()
        self.counts[status.session_id] = counts
        payload = status.model_dump_json().encode()
        return (
            self._delivery(status.session_id, Hook.model_validate_json(payload), replace(request, payload=payload)),
        )

    def _root(self, hook: Hook) -> UUID | None:
        if hook.hook_event_name == "SubagentStart" and hook.child:
            self.parents[hook.child] = hook.session_id
            return hook.session_id
        if not hook.subagent_type:
            return hook.session_id
        if hook.hook_event_name == "SessionEnd":
            self.parents.pop(hook.session_id, None)
        path = hook.transcript_path
        if path and path.parent.parent.name == "subagents":
            return UUID(path.parent.parent.parent.name)
        return self.parents.get(hook.session_id)

    def _delivery(self, root: UUID, hook: Hook, request: HarnessHookRequest) -> RawEvent:
        session = ids.SessionId(str(root))
        lead = ids.ActorId(f"{session}:lead")
        actor = lead
        if hook.subagent_type:
            actor = ids.ActorId(str(hook.child or hook.session_id))
        source = f"grok:hook:{session}:{actor}"
        position = hook.position
        return RawEvent(
            raw_event_id=ids.RawEventId(f"{source}:{position}"),
            harness=HARNESS,
            source_type="hook",
            source_name=str(self.directory / "agent-host/sessions" / str(session)),
            source_position=position,
            session_id=session,
            actor_id=actor,
            parent_actor_id=None if actor == lead else lead,
            observed_at=datetime.now(UTC).timestamp(),
            encoding="json",
            payload=request.payload,
            source_identity=source,
            terminal_window_id=request.terminal_window_id,
            harness_process_id=request.harness_process_id,
        )
