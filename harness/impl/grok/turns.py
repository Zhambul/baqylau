# Copyright (c) 2026 Zhambyl Yermagambet
"""Match tools without prompt IDs to the current Grok turn."""

from dataclasses import dataclass, field

from domain import event_conversation, event_shell, ids, outcomes
from domain.event_base import EventPayload
from harness.impl.grok import activity, dialogs, records

END_EVENTS = {"StopCancelled", "StopFailure", "Stop", "SubagentStop"}


def _follow_up(prompt: ids.TurnId) -> ids.TurnId:
    return ids.TurnId(f"{prompt}:stop-hook")


@dataclass
class Turn:
    """Track the open turn and its commands for one actor."""

    turn_id: ids.TurnId | None = None
    commands: set[ids.ShellId] = field(default_factory=set)
    dialog: dialogs.Dialog = field(default_factory=dialogs.Dialog)
    actor_name: str | None = None
    last_closed: ids.TurnId | None = None

    def apply(self, record: records.Activity) -> tuple[EventPayload, ...]:
        """Associate tools with a turn and close commands on interruption.

        Returns:
            All facts caused by the delivery.

        """
        event = record.hook_event_name
        prompt = record.prompt_id
        if event in END_EVENTS and prompt and prompt == self.last_closed and self.turn_id != _follow_up(prompt):
            return ()
        start = self._associate(record)
        facts = (*start, *self.dialog.observe(record), *activity.payloads(record))
        self._track(facts)
        if event in END_EVENTS:
            self.last_closed = prompt
            self.turn_id = None
            self.dialog = dialogs.Dialog()
            if event in {"StopCancelled", "StopFailure"}:
                facts = (
                    *facts,
                    *(
                        event_shell.ShellFinished(key, outcomes.Outcome.CANCELLED, None, None)
                        for key in sorted(self.commands)
                    ),
                )
            self.commands.clear()
        return facts

    def _associate(self, record: records.Activity) -> tuple[EventPayload, ...]:
        event = record.hook_event_name
        if event == "SubagentStart":
            self.actor_name = record.description
        if event == "UserPromptSubmit":
            record.description = self.actor_name
            self.turn_id = record.prompt_id
            return ()
        # A Stop hook can start more work with the same native prompt ID.
        # The first tool opens a new turn without another user message.
        if event == "PreToolUse" and self.last_closed and not self.turn_id:
            self.turn_id = _follow_up(self.last_closed)
            record.prompt_id = self.turn_id
            return (event_conversation.TurnStarted(None),)
        if self.turn_id and (not record.prompt_id or record.prompt_id == self.last_closed):
            record.prompt_id = self.turn_id
        elif not self.turn_id and event == "Stop" and record.stop_hook_active and record.prompt_id:
            # After a restart the Stop can be the first record we see.
            record.prompt_id = _follow_up(record.prompt_id)
        return ()

    def _track(self, facts: tuple[EventPayload, ...]) -> None:
        for fact in facts:
            if isinstance(fact, event_shell.ShellStarted):
                self.commands.add(fact.shell_id)
            if isinstance(fact, event_shell.ShellBackgrounded | event_shell.ShellFinished):
                self.commands.discard(fact.shell_id)
