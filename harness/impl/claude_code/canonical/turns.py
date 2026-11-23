# Copyright (c) 2026 Zhambyl Yermagambet
"""Which turn is open, per actor.

Claude Code announces no turn boundary of its own: its Stop hook says a turn
ENDED and nothing at all says one began, so every fact it reports used to carry
no turn. The user's PROMPT is the boundary — a turn is the answer to something
somebody asked — so a prompt opens one and everything until the Stop rides it.
The prompt hook of a task notification or a peer message opens the turn of the
lead (`hook_prompts`): the transcript gives no prompt record of the lead for it.
A slash command and a bash mode command are different: they open no turn,
because they can run locally and get no answer. The first answer to a command
opens its turn.

The hooks come at once, and the transcript comes later. So a Stop hook can
come before the final reply of its turn, and before the prompt record of its
own turn (`holds_early_stop`). A reply that ends a turn keeps its facts in that
turn, also when the next turn opened first.

Stop hook feedback opens a turn, because Claude Code continues with it. When a
Stop hook blocked the end too many times, Claude Code writes the feedback and
then ends the turn with no reply and no Stop hook (`ended_by_block_cap`).

Kept per actor because a subagent's turns are its own, and per session because
one translator serves every session in the process.

Two deliberate limits. An ordinary prompt that arrives while a turn is open
does not open a second one: an injection is part of that turn. A queued prompt
with `promptSource=queued` is different. Claude can write it before the native
interrupt marker, although it starts the work after the interrupt. That prompt
replaces the open turn, and the later marker still belongs to the replaced turn.
A queued prompt that Claude Code delivered to the running turn stays in that
turn, also when the Stop hook of the turn came before the delivery.

A turn is named by its prompt id when the prompt record has one; see
`prompt_turns` for why.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain.ids import ActorId, SessionId, TurnId
from harness.impl.claude_code.canonical.prompt_turns import hook_prompt_turn, prompt_turn_id
from harness.impl.claude_code.ids import ClaudeCodePromptId, ClaudeCodeTurnId, turn_id_from_claude_code

if TYPE_CHECKING:
    from harness.impl.claude_code.ids import ClaudeCodeMessageId
    from harness.models.raw_events import (
        RawEvent,
    )


@dataclass(frozen=True)
class OpenTurn:
    """Represent open turn."""

    session_id: SessionId
    actor_id: ActorId
    turn_id: TurnId


def _event_actor_key(raw_event: RawEvent) -> tuple[SessionId, ActorId]:
    return raw_event.session_id, raw_event.actor_id


def _pop_finished_turn(
    finished_turns: list[OpenTurn],
    session_id: SessionId,
    actor_id: ActorId,
) -> TurnId | None:
    index = next(
        (
            index
            for index, finished in enumerate(finished_turns)
            if finished.session_id == session_id and finished.actor_id == actor_id
        ),
        None,
    )
    if index is not None:
        return finished_turns.pop(index).turn_id
    return None


class _TurnState:
    """Store state shared by turn operations."""

    def __init__(self) -> None:
        """Initialize the object."""
        self._open: list[OpenTurn] = []
        self._queued_interrupts: list[OpenTurn] = []
        self._transcript_finished: list[OpenTurn] = []
        self._hook_finished: list[OpenTurn] = []
        self._response_turns: dict[
            tuple[SessionId, ActorId, ClaudeCodeMessageId],
            TurnId,
        ] = {}
        # Each turn name that an opened turn used. A later turn of the same
        # prompt gets another name, so its facts are not copies.
        self._named: set[OpenTurn] = set()
        # The Stop hooks that came before the transcript record of their own
        # prompt. The next turn that the transcript closes for the actor takes
        # one of them, in place of a Stop hook that is still to come.
        self._early_stops: list[OpenTurn] = []

    def _has_open_turn(self, session_id: SessionId, actor_id: ActorId) -> bool:
        return any(
            opened.session_id == session_id and opened.actor_id == actor_id
            for opened in self._open
        )

    def _forget_queued_interrupts(self, session_id: SessionId, actor_id: ActorId) -> None:
        """Forget the replaced turns of an actor whose turn ended normally.

        Claude Code can give a queued prompt to the running turn, and then no
        interrupt marker follows. A later marker interrupts a later turn.
        """
        self._queued_interrupts = [
            replaced
            for replaced in self._queued_interrupts
            if replaced.session_id != session_id or replaced.actor_id != actor_id
        ]


class _OpenTurnLifecycle(_TurnState):
    """Open, inspect, and close turns."""

    def begin(self, raw_event: RawEvent, turn_id: TurnId) -> bool:
        """Open a turn, unless one already is. True when this prompt started it.

        Returns:
            True when the stated condition is met; otherwise, false.

        """
        session_id, actor_id = _event_actor_key(raw_event)
        if self._has_open_turn(session_id, actor_id):
            return False
        opened = OpenTurn(session_id, actor_id, turn_id)
        self._open.append(opened)
        self._named.add(opened)
        return True

    def prompt_turn(
        self, raw_event: RawEvent, prompt_id: ClaudeCodePromptId | None, record_identity: str,
    ) -> TurnId:
        """Name the turn that a transcript prompt record opens.

        A record without a prompt id keeps its record name. A second turn with
        the same prompt id uses its record name too. Examples are a subagent
        that its lead resumes in the same prompt, and the Stop hook feedback
        after the answer to a monitor event: that event opens no turn, so its
        answer opened the turn of the prompt.

        Returns:
            The turn identifier.

        """
        return self.unused_turn(
            raw_event, None if prompt_id is None else prompt_turn_id(raw_event, prompt_id), record_identity,
        )

    def unused_turn(self, raw_event: RawEvent, turn_id: TurnId | None, record_identity: str) -> TurnId:
        """Return a turn name that no turn of the actor used, or the name of the record.

        Returns:
            The turn identifier.

        """
        if turn_id is None:
            return turn_id_from_claude_code(ClaudeCodeTurnId(record_identity))
        if OpenTurn(raw_event.session_id, raw_event.actor_id, turn_id) in self._named:
            return turn_id_from_claude_code(ClaudeCodeTurnId(record_identity))
        return turn_id

    def current(self, raw_event: RawEvent) -> TurnId | None:
        """Return the current.

        Returns:
            Current.

        """
        session_id, actor_id = _event_actor_key(raw_event)
        return next(
            (
                opened.turn_id
                for opened in self._open
                if opened.session_id == session_id and opened.actor_id == actor_id
            ),
            None,
        )

    def close(self, raw_event: RawEvent) -> TurnId | None:
        """Close close.

        Returns:
            The turn id.

        """
        session_id, actor_id = _event_actor_key(raw_event)
        index = next(
            (
                index
                for index, opened in enumerate(self._open)
                if opened.session_id == session_id and opened.actor_id == actor_id
            ),
            None,
        )
        return None if index is None else self._open.pop(index).turn_id


class _TurnCompletion(_OpenTurnLifecycle):
    """Join transcript and hook turn completions."""

    def waits_for_answer(self, raw_event: RawEvent, claude_code_message_id: ClaudeCodeMessageId) -> bool:
        """Tell whether an answer has no turn yet.

        A Stop hook can close the turn before the transcript has its answer.
        That answer, and a later copy of a finished answer, have a turn.

        Returns:
            True when no turn is open, no Stop hook waits for the answer, and the answer is new.

        """
        session_id, actor_id = raw_event.session_id, raw_event.actor_id
        hook_closed = any(
            finished.session_id == session_id and finished.actor_id == actor_id
            for finished in self._hook_finished
        )
        known = (session_id, actor_id, claude_code_message_id) in self._response_turns
        return not (hook_closed or known or self._has_open_turn(session_id, actor_id))

    def finished_by_transcript(
        self,
        raw_event: RawEvent,
        claude_code_message_id: ClaudeCodeMessageId,
    ) -> TurnId | None:
        """Correlate all copies of one response with one turn.

        Claude can write two cumulative transcript rows for one response. Its
        Stop hook can also arrive before either row. The stable response ID
        makes those copies one observation, and the hook-finished queue keeps a
        Stop that arrived first attached to the response that follows it.

        Returns:
            The turn id.

        """
        response_key = (*_event_actor_key(raw_event), claude_code_message_id)
        known = self._response_turns.get(response_key)
        if known is not None:
            return known

        session_id, actor_id = _event_actor_key(raw_event)
        resolved_turn_id = _pop_finished_turn(self._hook_finished, session_id, actor_id)
        if resolved_turn_id is None:
            resolved_turn_id = self.close(raw_event)
            if resolved_turn_id is not None and _pop_finished_turn(self._early_stops, session_id, actor_id) is None:
                self._transcript_finished.append(OpenTurn(session_id, actor_id, resolved_turn_id))
        if resolved_turn_id is not None:
            self._response_turns[response_key] = resolved_turn_id
            self._forget_queued_interrupts(session_id, actor_id)
        return resolved_turn_id

    def holds_early_stop(self, raw_event: RawEvent) -> bool:
        """Keep a Stop hook that came before the transcript record of its own prompt.

        The Stop hook names the prompt of its turn. When the transcript did not
        close a turn first, and no turn of the actor used the name of that
        prompt, the transcript did not show the prompt yet. In the e2e, Claude
        Code answered a queued prompt after an interrupt at once and gave the
        Stop hook before it wrote the prompt and the interrupt marker
        (2026-11-23). That Stop closed the interrupted turn, so the marker
        aborted the new turn. A kept Stop closes no turn: the transcript closes
        the turn with the final reply, and the Stop then waits for nothing.

        Returns:
            True when the Stop hook is kept and gives no turn finish.

        """
        prompt_turn = hook_prompt_turn(raw_event)
        if prompt_turn is None:
            return False
        stopped = OpenTurn(raw_event.session_id, raw_event.actor_id, prompt_turn)
        closed_first = any(
            finished.session_id == stopped.session_id and finished.actor_id == stopped.actor_id
            for finished in self._transcript_finished
        )
        if closed_first or stopped in self._named:
            return False
        self._early_stops.append(stopped)
        return True

    def finished_by_hook(self, raw_event: RawEvent) -> TurnId | None:
        """Close a turn, or confirm a turn that its transcript closed first.

        Returns:
            The turn id.

        """
        session_id, actor_id = _event_actor_key(raw_event)
        turn_id = _pop_finished_turn(self._transcript_finished, session_id, actor_id)
        if turn_id is not None:
            return turn_id
        turn_id = self.close(raw_event)
        if turn_id is not None:
            self._hook_finished.append(
                OpenTurn(session_id, actor_id, turn_id),
            )
            self._forget_queued_interrupts(session_id, actor_id)
        return turn_id

    def ended_by_block_cap(self, raw_event: RawEvent) -> TurnId | None:
        """Close the turn that the last Stop hook feedback opened, when Claude Code ended it.

        No reply and no Stop hook follow this end, so nothing waits for it:
        a waiting close would make the next Stop hook confirm this turn, and
        not close its own turn.

        Returns:
            The turn id, or None when no turn is open.

        """
        turn_id = self.close(raw_event)
        if turn_id is not None:
            self._forget_queued_interrupts(raw_event.session_id, raw_event.actor_id)
        return turn_id


class TurnSemantics(_TurnCompletion):
    """Track Claude Code turns by session and actor."""

    def delivered_turn(self, raw_event: RawEvent) -> TurnId | None:
        """Return the turn that Claude Code delivered a queued prompt to.

        When the answer comes at once, the pushed Stop hook can close that turn
        before the next read of the transcript has the delivery. No other Stop
        follows, so the delivery joins the closed turn, as its answer does.

        Returns:
            The open turn, the turn whose Stop hook came before its answer, or None.

        """
        waiting = (
            finished.turn_id
            for finished in self._hook_finished
            if finished.session_id == raw_event.session_id and finished.actor_id == raw_event.actor_id
        )
        return self.current(raw_event) or next(waiting, None)

    def replace_for_queued_prompt(self, raw_event: RawEvent) -> TurnId | None:
        """Close the old turn before Claude's queued prompt starts a new one.

        Returns:
            The turn id.

        """
        turn_id = self.close(raw_event)
        if turn_id is not None:
            self._queued_interrupts.append(
                OpenTurn(raw_event.session_id, raw_event.actor_id, turn_id),
            )
        return turn_id

    def interrupted(self, raw_event: RawEvent) -> tuple[TurnId | None, bool]:
        """Return the interrupted turn and whether its abort fact exists.

        Returns:
            Interrupted turn and whether its abort fact exists.

        """
        session_id, actor_id = _event_actor_key(raw_event)
        index = next(
            (
                index
                for index, opened in enumerate(self._queued_interrupts)
                if opened.session_id == session_id and opened.actor_id == actor_id
            ),
            None,
        )
        if index is not None:
            return self._queued_interrupts.pop(index).turn_id, True
        return self.close(raw_event), False

    def release_session(self, session_id: SessionId) -> None:
        """Release any turn that outlived a finished native session."""
        self._open = [opened for opened in self._open if opened.session_id != session_id]
        self._queued_interrupts = [opened for opened in self._queued_interrupts if opened.session_id != session_id]
        self._transcript_finished = [
            finished for finished in self._transcript_finished if finished.session_id != session_id
        ]
        self._hook_finished = [finished for finished in self._hook_finished if finished.session_id != session_id]
        self._early_stops = [stopped for stopped in self._early_stops if stopped.session_id != session_id]
        self._named = {named for named in self._named if named.session_id != session_id}
        for key in tuple(self._response_turns):
            if key[0] == session_id:
                self._response_turns.pop(key)
