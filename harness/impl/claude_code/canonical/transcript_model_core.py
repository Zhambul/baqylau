# Copyright (c) 2026 Zhambyl Yermagambet
"""Define core Claude transcript record types."""

from dataclasses import dataclass
from enum import StrEnum

from harness.impl.claude_code.ids import ClaudeCodeCompactionId


class TranscriptKind(StrEnum):
    """Represent transcript kind."""

    BAD = "bad"
    COMPACT = "compact"
    COMPACT_SUMMARY = "compact_summary"
    RECAP = "recap"
    PROMPT = "prompt"
    SLASH_COMMAND = "slash_command"
    COMMAND_OUTPUT = "command_output"
    TEAM_MESSAGE = "teammsg"
    TOOL_RESULTS = "results"
    ASSISTANT = "assistant"
    MONITOR_EVENT = "monitor_event"
    MONITOR_ENDED = "monitor_ended"
    ACTOR_ASSIGNMENT_FINISHED = "actor_assignment_finished"
    BACKGROUND_COMMAND_COMPLETED = "background_command_completed"
    GOAL = "goal"
    QUEUE_RETURNED = "queue_returned"
    BLOCK_CAP = "block_cap"


@dataclass(frozen=True)
class BadTranscriptRecord:
    """Represent bad transcript record."""

    raw: str
    kind: TranscriptKind = TranscriptKind.BAD


@dataclass(frozen=True)
class CompactTranscriptRecord:
    """Represent compact transcript record."""

    before_tokens: int | None
    after_tokens: int | None = None
    kind: TranscriptKind = TranscriptKind.COMPACT


@dataclass(frozen=True)
class CompactSummaryTranscriptRecord:
    """Represent compact summary transcript record."""

    text: str
    boundary_id: ClaudeCodeCompactionId | None
    before_tokens: int | None = None
    after_tokens: int | None = None
    kind: TranscriptKind = TranscriptKind.COMPACT_SUMMARY


@dataclass(frozen=True)
class BlockCapTranscriptRecord:
    """Represent the end of a turn that a Stop hook blocked too many times.

    Claude Code ends a turn when a Stop hook blocked its end a number of
    times in a row (9 by default, `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`). It
    writes the last Stop hook feedback first, then this warning. No reply
    and no Stop hook follow.
    """

    kind: TranscriptKind = TranscriptKind.BLOCK_CAP


@dataclass(frozen=True)
class TextTranscriptRecord:
    """Represent text transcript record."""

    text: str
    kind: TranscriptKind


@dataclass(frozen=True)
class PromptTranscriptRecord:
    """Represent prompt transcript record.

    A local prompt is a bash mode command or its output. Claude Code sends
    no model request for it, so it opens no turn. A delivered prompt is a
    queued prompt that Claude Code gave to the running turn.
    """

    text: str
    meta: bool = False
    interrupted: bool = False
    queued: bool = False
    resumed: bool = False
    local: bool = False
    delivered: bool = False
    kind: TranscriptKind = TranscriptKind.PROMPT
