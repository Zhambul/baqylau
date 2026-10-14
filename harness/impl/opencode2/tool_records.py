# Copyright (c) 2026 Zhambyl Yermagambet
"""Read saved native tool details."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from domain.ids import SessionId, SkillId
from harness.impl.opencode2.file_records import NativeFileChange, NativeFileInput
from harness.impl.opencode2.question_records import NativeQuestion

NATIVE_FIELDS = ConfigDict(extra="ignore")
SHELL_TOOL = "shell"
SUBAGENT_TOOL = "subagent"
QUESTION_TOOL = "question"
SKILL_TOOL = "skill"
WEB_FETCH_TOOL = "webfetch"
WEB_SEARCH_TOOL = "websearch"
WRITE_TOOL = "write"
# The patch tool applies one text patch that can add, change, delete, and move
# files. It gives no path of its own: it names each file it wrote in its result.
FILE_TOOLS = frozenset(("read", WRITE_TOOL, "edit", "patch"))
# The native tools whose input Baqylau reads. Another tool, for example an MCP
# tool, has its own input shape, and its `id` can be a number.
INPUT_TOOLS = frozenset((
    *FILE_TOOLS, SHELL_TOOL, SUBAGENT_TOOL, QUESTION_TOOL, SKILL_TOOL, WEB_FETCH_TOOL, WEB_SEARCH_TOOL,
))


class NativeInput(NativeFileInput):
    """Read shell input without changing other tool inputs."""

    model_config = NATIVE_FIELDS
    command: str | None = None
    background: bool = False
    description: str | None = None
    prompt: str | None = None
    questions: tuple[NativeQuestion, ...] = ()
    query: str | None = None
    url: str | None = None
    skill_id: SkillId | None = Field(default=None, alias="id")


class ForeignToolInput(BaseModel):
    """Accept the input of a tool that Baqylau does not read.

    The fields are the tool's own: for example, the `id` of an MCP tool can be
    a number.
    """

    model_config = NATIVE_FIELDS


class NativeTool(BaseModel):
    """Keep the tool name beside later tool events."""

    name: str
    given_input: NativeInput | ForeignToolInput | None = Field(
        default=None, alias="input", union_mode="left_to_right",
    )

    @property
    def input(self) -> NativeInput | None:
        """The input of a native tool that Baqylau reads, or None for another tool."""
        if self.name in INPUT_TOOLS and isinstance(self.given_input, NativeInput):
            return self.given_input
        return None

    @model_validator(mode="after")
    def _known_input(self) -> Self:
        """Refuse a changed input shape of a native tool that Baqylau reads.

        Returns:
            The tool.

        Raises:
            ValueError: If the input of a known native tool has another shape.

        """
        if self.name in INPUT_TOOLS and isinstance(self.given_input, ForeignToolInput):
            message = "the input of a known native tool has an unknown shape"
            raise ValueError(message)
        return self


class NativeContent(BaseModel):
    """Read text parts from a tool result."""

    model_config = NATIVE_FIELDS
    type: str
    text: str | None = None


class NativeMetadata(BaseModel):
    """Read the reported shell exit code."""

    model_config = NATIVE_FIELDS
    exit: int | None = None
    session_id: SessionId | None = Field(default=None, alias="sessionID")
    status: str | None = None
    answers: tuple[tuple[str, ...], ...] = ()
    files: tuple[NativeFileChange, ...] = ()


class NativeToolError(BaseModel):
    """Read the native tool failure reason."""

    model_config = NATIVE_FIELDS
    type: str
    message: str
