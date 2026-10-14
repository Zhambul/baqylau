# Copyright (c) 2026 Zhambyl Yermagambet
"""The PreToolUse reply that changes the command of one Bash call."""

from __future__ import annotations

import pydantic


class NativeToolInput(pydantic.BaseModel):
    """The input of one Bash call as Claude Code sent it.

    Extra keys are KEPT, because Claude Code replaces the whole input with the
    changed input. For example, `dangerouslyDisableSandbox` must stay.
    """

    model_config = pydantic.ConfigDict(extra="allow")
    command: str | list[str] | None = None


class NativeHookDelivery(pydantic.BaseModel):
    """The part of one hook delivery that the changed input comes from."""

    model_config = pydantic.ConfigDict(frozen=True)
    tool_input: NativeToolInput = pydantic.Field(default_factory=NativeToolInput)


class HookSpecificOutput(pydantic.BaseModel):
    """Represent hook specific output."""

    model_config = pydantic.ConfigDict(frozen=True, populate_by_name=True)
    hook_event_name: str = pydantic.Field(alias="hookEventName")
    permission_decision: str = pydantic.Field(alias="permissionDecision")
    updated_input: NativeToolInput = pydantic.Field(alias="updatedInput")


class HookReply(pydantic.BaseModel):
    """Represent hook reply."""

    model_config = pydantic.ConfigDict(frozen=True, populate_by_name=True)
    hook_specific_output: HookSpecificOutput = pydantic.Field(alias="hookSpecificOutput")

    @classmethod
    def encode_command(cls, delivery: bytes, command: str) -> bytes:
        """Encode a hook reply with an allowed replacement command.

        The reply keeps every key of the native input in `delivery` and
        changes only the command.

        Returns:
            The JSON reply followed by a newline, encoded as bytes.

        """
        native_input = NativeHookDelivery.model_validate_json(delivery).tool_input
        native_input.command = command
        reply = cls(
            hookSpecificOutput=HookSpecificOutput(
                hookEventName="PreToolUse",
                permissionDecision="allow",
                updatedInput=native_input,
            ),
        )
        return f"{reply.model_dump_json(by_alias=True, exclude_none=True)}\n".encode()
