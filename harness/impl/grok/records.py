# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the native Grok activity fields."""

from pydantic import AliasChoices, BaseModel, Field, field_validator

from domain.ids import ShellId, TaskId, TurnId
from harness.impl.grok.gateway import Hook
from harness.impl.grok.question_records import Question, Selection


class Reference(BaseModel):
    """Read one search result."""

    chunk: str = ""


class Todo(BaseModel):
    """Read one item in a task list."""

    id: TaskId
    content: str
    status: str


class Success(BaseModel):
    """Read successful tool results."""

    todos: tuple[Todo, ...] = ()
    references: tuple[Reference, ...] = ()
    markdown: str | None = None
    answers: tuple[Selection, ...] = ()
    content: str | None = None


class ToolInput(BaseModel):
    """Read the input of file and command tools."""

    plan: str | None = None
    query: str | None = None
    url: str | None = None
    command: str | None = None
    path: str | None = Field(None, validation_alias=AliasChoices("path", "file_path"))
    content: str | None = None
    old_string: str | None = None
    new_string: str | None = None
    questions: tuple[Question, ...] = ()


class ToolResult(BaseModel):
    """Read the byte array that Grok returns for a shell command."""

    task_id: TaskId | None = None
    type: str | None = None
    edits: ToolInput | None = Field(None, alias="EditsApplied")
    success: Success | None = None
    output: list[int] | str | None = None
    exit_code: int | None = None


class Activity(Hook):
    """Read the fields for one turn."""

    notification_type: str | None = None
    used_tokens: int | None = None
    window_tokens: int | None = None
    prompt_id: TurnId | None = Field(None, alias="promptId")
    prompt: str | None = None
    stop_hook_active: bool = False
    last_assistant_message: str | None = None
    tool_name: str | None = None
    tool_use_id: ShellId | None = None
    tool_input: ToolInput | None = None
    tool_response: ToolResult | str | None = None
    error: str | None = None

    @field_validator("tool_use_id")
    @classmethod
    def single_line(cls, shell_id: ShellId | None) -> ShellId | None:
        """Keep both parts of a native call ID on one line.

        Returns:
            A stable identifier for API paths and DOM attributes.

        """
        return ShellId(":".join(shell_id.splitlines())) if shell_id else None
