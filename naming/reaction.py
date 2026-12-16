# Copyright (c) 2026 Zhambyl Yermagambet
"""Create automatic naming jobs from semantic user prompts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.content import TextContent
from domain.event_conversation import MessageCreated
from domain.naming import CONVERSATION_JOB_KEY_PREFIX, INITIAL_JOB_KEY_PREFIX, NamingJob
from naming.session_prompt import is_answer
from naming.titles import bounded_prompt

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from domain.session_state import SessionFacts
    from harness.registry import HarnessRegistry
    from repository.contract.naming import NamingJobRepository


class AutomaticNamingReaction:
    """Enqueue the first user prompt when a harness needs generic naming."""

    def __init__(
        self,
        harness_registry: HarnessRegistry,
        naming_job_repository: NamingJobRepository,
    ) -> None:
        """Create a reaction with harness and job repositories."""
        self.registry = harness_registry
        self.jobs = naming_job_repository

    def react(self, event: CanonicalEvent[EventPayload]) -> None:
        """Enqueue a valid first prompt for generic naming."""
        payload = event.payload
        prompt_content = _user_prompt_content(payload)
        if prompt_content is None:
            return
        if self.registry.plugin(event.harness).harness_info.supports_native_initial_naming:
            return
        prompt = bounded_prompt(prompt_content.text)
        if prompt:
            self.jobs.enqueue(
                NamingJob(f"{INITIAL_JOB_KEY_PREFIX}{event.session_id}", event.session_id, prompt),
            )


def _user_prompt_content(payload: EventPayload) -> TextContent | None:
    if not isinstance(payload, MessageCreated):
        return None
    if payload.role != "user" or payload.phase != "prompt":
        return None
    return payload.content if isinstance(payload.content, TextContent) else None


class ConversationNamingListener:
    """Queue one title after the lead agent gives a complete answer."""

    def __init__(self, naming_job_repository: NamingJobRepository) -> None:
        """Keep the queue that persists across restarts."""
        self.jobs = naming_job_repository

    def applied(self, canonical_event: CanonicalEvent[EventPayload], session_facts: SessionFacts | None) -> None:
        """Leave the initial title in place until the worker has a new title."""
        if session_facts is None or canonical_event.actor_id != session_facts.lead_actor_id:
            return
        if session_facts.custom_title_internal or session_facts.conversation_title_internal:
            return
        payload = canonical_event.payload
        if not session_facts.prompt_title_internal or not isinstance(payload, MessageCreated) or not is_answer(payload):
            return
        # The worker reads the committed messages. Only the session key goes in the queue.
        key = f"{CONVERSATION_JOB_KEY_PREFIX}{canonical_event.session_id}"
        self.jobs.enqueue(NamingJob(key, canonical_event.session_id, ""))
