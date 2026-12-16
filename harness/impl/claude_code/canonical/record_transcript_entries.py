# Copyright (c) 2026 Zhambyl Yermagambet
"""Record transcript entries."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from harness.impl.claude_code.canonical.record_common import FOREIGN, OPEN_FOREIGN, ForeignMetadata, ToolLimits
from harness.impl.claude_code.canonical.record_tool_response import HookEffort, ToolResponse
from harness.impl.claude_code.canonical.record_tool_response_base import ToolResponseBlocks
from harness.impl.claude_code.canonical.record_transcript_common import (
    CompactMetadata,
    HookSummaryInfo,
    Origin,
    TurnPosition,
)
from harness.impl.claude_code.canonical.record_usage import SYNTHETIC_MODEL_ID, MessageObject
from harness.impl.claude_code.ids import (
    ClaudeCodeSessionId,
)


class TeammateIdleNotificationDocument(BaseModel):
    """The JSON body in one Claude team ``idle_notification`` message.

    `result` arrived with Claude Code 2.1.269 (observed 2026-09-13) and holds
    the final answer of the teammate. It is listed because this model FORBIDS an
    unknown field, and a notification it refuses leaves the lead waiting for a
    subagent that has already finished. Claude Code 2.1.296 can send `result`
    with no `idleReason`, and 2.1.299 added `summary`, the short line of the
    teammate's last message.
    """

    model_config = FOREIGN
    type: Literal["idle_notification"] = "idle_notification"
    from_: str = Field(alias="from")
    timestamp: str | None = None
    idle_reason: Annotated[str | None, Field(alias="idleReason")] = None
    failure_reason: Annotated[str | None, Field(alias="failureReason")] = None
    summary: str | None = None
    result: str | None = None


class TeammateMessageBodyHeader(BaseModel):
    """Only the discriminator for an optional JSON teammate message body."""

    model_config = OPEN_FOREIGN
    type: str | None = None


class ExecutedInput(BaseModel):
    """What changed the input of a tool call before it ran (Claude Code 2.1.333)."""

    model_config = FOREIGN
    # Corpus: ["settings-hook"], when a PreToolUse hook from the settings gave an
    # `updatedInput`. The baqylau hook does so to copy the output of a Bash call.
    sources: list[str]


class UserRecord(BaseModel):
    """Represent user record."""

    model_config = FOREIGN
    type: Literal["user"] = "user"
    message: MessageObject | None = None
    origin: Origin | None = None
    # The tool result sidecar — GENUINELY open (module header): its shape
    # varies by WHICH tool answered, from a plain string to any of the
    # dozens of per-tool result documents toolUseResult.py's corpus scan
    # turned up. Read generically here; the specific tool's RESPONSE model
    # (ToolResponse below) validates it once the call it answers is known.
    tool_use_result: Annotated[ToolResponse | ToolResponseBlocks | str | None, Field(alias="toolUseResult")] = None
    uuid: str | None = None
    parent_uuid: Annotated[str | None, Field(alias="parentUuid")] = None
    external_session_id: Annotated[str | None, Field(alias="sessionId")] = None
    session_id: ClaudeCodeSessionId | None = None
    timestamp: str | None = None
    cwd: str | None = None
    git_branch: Annotated[str | None, Field(alias="gitBranch")] = None
    entrypoint: str | None = None
    slug: str | None = None
    user_type: Annotated[str | None, Field(alias="userType")] = None
    version: str | None = None
    agent_id: Annotated[str | None, Field(alias="agentId")] = None
    is_sidechain: Annotated[bool | None, Field(alias="isSidechain")] = None
    # Claude Code 2.1.337: see `ToolLimits`.
    tool_limits: Annotated[ToolLimits | None, Field(alias="toolLimits")] = None
    is_meta: Annotated[bool | None, Field(alias="isMeta")] = None
    is_compact_summary: Annotated[bool | None, Field(alias="isCompactSummary")] = None
    # Claude Code 2.1.294 marks the `/compact` command output that repeats the
    # compaction summary (corpus: true). Nothing here reads it.
    repeats_compact_summary: Annotated[bool | None, Field(alias="repeatsCompactSummary")] = None
    is_visible_in_transcript_only: Annotated[bool | None, Field(alias="isVisibleInTranscriptOnly")] = None
    interrupted_message_id: Annotated[str | None, Field(alias="interruptedMessageId")] = None
    permission_mode: Annotated[str | None, Field(alias="permissionMode")] = None
    prompt_id: Annotated[str | None, Field(alias="promptId")] = None
    # Claude Code 2.1.331 names the prompt of the turn on a typed prompt
    # (corpus: the same id as `promptId`). Nothing here reads it.
    turn_prompt_id: Annotated[str | None, Field(alias="turnPromptId")] = None
    prompt_source: Annotated[str | None, Field(alias="promptSource")] = None
    # Claude Code 2.1.332 writes when a queued prompt or a task notice was sent,
    # in Unix milliseconds (corpus: 1795571567704). Nothing here reads it.
    sent_at_ms: Annotated[int | None, Field(alias="sentAtMs")] = None
    # Claude Code 2.1.x names where the prompt came from (corpus: "human").
    turn_origin: Annotated[str | None, Field(alias="turnOrigin")] = None
    turn_position: Annotated[TurnPosition | None, Field(alias="turnPosition")] = None
    source_tool_assistant_uuid: Annotated[str | None, Field(alias="sourceToolAssistantUUID")] = None
    source_tool_use_id: Annotated[str | None, Field(alias="sourceToolUseID")] = None
    tool_denial_kind: Annotated[str | None, Field(alias="toolDenialKind")] = None
    # Claude Code 2.1.326 marks a tool call that the person refused before it
    # ran (corpus: true, with `toolDenialKind: "user-rejected"`). Claude Code
    # writes only true, or no key. `toolDenialKind` already marks the refusal,
    # so nothing here reads it.
    tool_denial_before_run: Annotated[bool | None, Field(alias="toolDenialBeforeRun")] = None
    turn_companion: Annotated[bool | None, Field(alias="turnCompanion")] = None
    # Claude Code 2.1.309 names the assistant response that a safety classifier
    # stopped, on the meta note that tells the model so (corpus:
    # "msg_011CgK5iwB7XfwfUchAnTJMh"). Nothing here reads it.
    refused_message_id: Annotated[str | None, Field(alias="refusedMessageId")] = None
    # Claude Code 2.1.339 names the kind of the first prompt of a subagent
    # transcript (e2e: "asked"), tells when a refused tool call stopped (e2e:
    # "stopped_during_run", with `toolDenialKind: "user-rejected"`; binary:
    # also "stopped_before_run"), and marks a meta note that Claude Code wrote
    # itself (e2e: true, with `isMeta` and `turnCompanion`, on the note "Your
    # previous response had no visible output"). Nothing here reads them.
    brief: str | None = None
    tool_call_ended: Annotated[str | None, Field(alias="toolCallEnded")] = None
    own_note: Annotated[bool | None, Field(alias="ownNote")] = None
    queue_skip_attachments: Annotated[bool | None, Field(alias="queueSkipAttachments")] = None
    # Claude Code 2.1.299 marks a queued background task notice that only goes
    # into the transcript (corpus: true). TranscriptDocument reads it: such a
    # notice opens no turn.
    queue_transcript_only: Annotated[bool | None, Field(alias="queueTranscriptOnly")] = None
    # Claude Code 2.1.299 marks a queued message from another session that
    # skips slash command parsing (corpus: true). Nothing here reads it.
    queue_skip_slash_commands: Annotated[bool | None, Field(alias="queueSkipSlashCommands")] = None
    # Claude Code 2.1.301 can join background task notices into one record and
    # names the length, the owner and the run of each joined notice (corpus:
    # [474], [true], ["0mvb35cr8-2fea3d9c"]). The content keeps each
    # `<task-notification>` block, so nothing here reads these lists.
    joined_notice_lengths: Annotated[list[int] | None, Field(alias="joinedNoticeLengths")] = None
    joined_notice_own: Annotated[list[bool] | None, Field(alias="joinedNoticeOwn")] = None
    joined_notice_run_ids: Annotated[list[str] | None, Field(alias="joinedNoticeRunIds")] = None
    # Claude Code 2.1.x queues a goal check-in with a priority (corpus: "later") and its origin.
    queue_priority: Annotated[str | None, Field(alias="queuePriority")] = None
    queue_origin: Annotated[Origin | None, Field(alias="queueOrigin")] = None
    user_feedback: Annotated[ForeignMetadata | str | None, Field(alias="userFeedback")] = None
    # Claude Code 2.1.293 names who allowed the tool call that a tool result
    # answers (corpus: {"decision": "accept", "source": "config", "reasonType": "mode"}).
    permission_decision: Annotated[ForeignMetadata | None, Field(alias="permissionDecision")] = None
    # Claude Code 2.1.333 names what changed the input of the tool call before
    # it ran (corpus: {"sources": ["settings-hook"]}). The record does not hold
    # the changed input, so nothing here reads it.
    executed_input: Annotated[ExecutedInput | None, Field(alias="executedInput")] = None
    # Claude Code 2.1.333 marks a screened tool result (corpus: false, and true
    # only on Write and Edit results). The content of the result does not
    # change, so nothing here reads it.
    tool_result_screened: Annotated[bool | None, Field(alias="toolResultScreened")] = None
    # Claude Code 2.1.334 tells why a file tool refused the call (corpus:
    # {"reason": "file_not_found"}). The binary also writes "not_read",
    # "changed_since_read", "no_change", "text_not_found", {"reason":
    # "text_repeated", "matches": 2} and a "suggestion" path, and it maps
    # other errors to a refusal at run time, so the shape stays open. The
    # content of the result already holds the error text, so nothing here
    # reads it.
    tool_result_file_refusal: Annotated[ForeignMetadata | None, Field(alias="toolResultFileRefusal")] = None
    # Claude Code 2.1.333 or earlier tells how to repair a refused tool call
    # (binary: {"kind": "allow_rule", "tool": ...}, {"kind": "advice_to_claude"},
    # "memory_paused", "sandbox_violation", "auth_expired", "mcp_needs_auth"
    # with "servers", and more). It also names the slash command of a Skill
    # call that runs only when the person types it (binary: the command name).
    # No live record and no e2e record has them yet. The content of the result
    # already holds the error text, so nothing here reads them.
    tool_result_remedy: Annotated[ForeignMetadata | None, Field(alias="toolResultRemedy")] = None
    tool_result_typed_command: Annotated[str | None, Field(alias="toolResultTypedCommand")] = None
    # Claude Code 2.1.307 tells whether the sandbox ran the tool call that a
    # tool result answers (corpus: false). Nothing here reads it.
    sandboxed: bool | None = None
    # Claude Code 2.1.325 marks a tool result that holds the words of the
    # person, for example the reason why the person refused the tool call
    # (corpus: true). `userFeedback` already holds the words, so nothing here
    # reads it.
    holds_persons_words: Annotated[bool | None, Field(alias="holdsPersonsWords")] = None
    image_paste_ids: Annotated[list[str | int] | None, Field(alias="imagePasteIds")] = None
    mcp_meta: Annotated[ForeignMetadata | None, Field(alias="mcpMeta")] = None
    # Claude Code 2.1.330 marks the result of an MCP tool call that is not
    # read-only (corpus: "no_hint", on Chrome tool results). Nothing here reads it.
    mcp_call_not_read_only: Annotated[str | None, Field(alias="mcpCallNotReadOnly")] = None
    # Claude Code 2.1.296 marks the meta note that asks the model to wrap up
    # near a usage limit (corpus: "wrap_up"). Nothing here reads it.
    usage_limit_note: Annotated[str | None, Field(alias="usageLimitNote")] = None
    # Claude Code 2.1.331 names where the record came from (corpus: "recorded"
    # for a prompt, "local" for a local command, "harness" and "hook").
    # The content already tells the kind of record, so nothing here reads it.
    row_source: Annotated[str | None, Field(alias="rowSource")] = None
    # Claude Code 2.1.331 marks the text of a hook, for example the feedback of
    # a Stop hook, and adds the line that tells the model so (corpus: true,
    # "The text below is the output of a hook, not a message from the user.").
    # The content keeps the hook text, so nothing here reads them.
    hook_text: Annotated[bool | None, Field(alias="hookText")] = None
    hook_text_lead: Annotated[str | None, Field(alias="hookTextLead")] = None


class ReplyMaker(StrEnum):
    """The maker of a reply that the assistant record model accepts (`madeBy`)."""

    MODEL = "model"
    OTHER = "other"


class AssistantRecord(BaseModel):
    """Represent assistant record."""

    model_config = FOREIGN
    type: Literal["assistant"] = "assistant"
    message: MessageObject | None = None
    uuid: str | None = None
    parent_uuid: Annotated[str | None, Field(alias="parentUuid")] = None
    external_session_id: Annotated[str | None, Field(alias="sessionId")] = None
    session_id: ClaudeCodeSessionId | None = None
    timestamp: str | None = None
    cwd: str | None = None
    git_branch: Annotated[str | None, Field(alias="gitBranch")] = None
    entrypoint: str | None = None
    slug: str | None = None
    user_type: Annotated[str | None, Field(alias="userType")] = None
    version: str | None = None
    agent_id: Annotated[str | None, Field(alias="agentId")] = None
    is_sidechain: Annotated[bool | None, Field(alias="isSidechain")] = None
    # Claude Code 2.1.337: see `ToolLimits`.
    tool_limits: Annotated[ToolLimits | None, Field(alias="toolLimits")] = None
    is_aborted_mid_stream: Annotated[bool | None, Field(alias="isAbortedMidStream")] = None
    is_api_error_message: Annotated[bool | None, Field(alias="isApiErrorMessage")] = None
    api_error_code: Annotated[str | None, Field(alias="apiErrorCode")] = None
    api_error_type: Annotated[str | None, Field(alias="apiErrorType")] = None
    api_error_status: Annotated[str | int | None, Field(alias="apiErrorStatus")] = None
    # Claude Code 2.1.296 names the API error of a synthetic reply (corpus:
    # "usage_limit_reached") and its rate limit data. `isApiErrorMessage`
    # already marks the reply, so nothing here reads them.
    api_error: Annotated[str | None, Field(alias="apiError")] = None
    api_error_params: Annotated[ForeignMetadata | None, Field(alias="apiErrorParams")] = None
    error: str | None = None
    error_details: Annotated[ForeignMetadata | str | None, Field(alias="errorDetails")] = None
    request_id: Annotated[str | None, Field(alias="requestId")] = None
    # Claude Code 2.1.300 names the request record of the reply (corpus: a UUID).
    request_ref: Annotated[str | None, Field(alias="requestRef")] = None
    api_block_index: Annotated[int | None, Field(alias="apiBlockIndex")] = None
    effort: str | HookEffort | None = None
    per_turn_effort: Annotated[str | HookEffort | None, Field(alias="perTurnEffort")] = None
    # Claude Code 2.1.x names the advisor model that reviewed the answer
    # (corpus: every assistant record carries it, e.g. "claude-opus-5").
    advisor_model: Annotated[str | None, Field(alias="advisorModel")] = None
    native_tool_inputs: Annotated[ForeignMetadata | None, Field(alias="wireToolInputs")] = None
    native_ingest_context: Annotated[ForeignMetadata | None, Field(alias="wireIngestContext")] = None
    attribution_agent: Annotated[str | None, Field(alias="attributionAgent")] = None
    attribution_mcp_server: Annotated[str | None, Field(alias="attributionMcpServer")] = None
    attribution_mcp_tool: Annotated[str | None, Field(alias="attributionMcpTool")] = None
    attribution_plugin: Annotated[str | None, Field(alias="attributionPlugin")] = None
    attribution_skill: Annotated[str | None, Field(alias="attributionSkill")] = None
    quota_limits: Annotated[ForeignMetadata | None, Field(alias="quotaLimits")] = None
    # Claude Code 2.1.287 reports how long a thinking block took (corpus: 1229).
    thinking_duration_ms: Annotated[int | float | None, Field(alias="thinkingDurationMs")] = None
    # Claude Code 2.1.287 marks a reply that stopped after its output (corpus: true).
    truncated_after_output: Annotated[bool | None, Field(alias="truncatedAfterOutput")] = None
    # Claude Code 2.1.295 names the model that the reply asked for (corpus: "claude-haiku-5-5").
    requested_model: Annotated[str | None, Field(alias="requestedModel")] = None
    # Claude Code 2.1.296 names how a thinking block is shown (corpus: "updates").
    thinking_display: Annotated[str | None, Field(alias="thinkingDisplay")] = None
    # Claude Code 2.1.318 names the prompt cache time that the request asked
    # for (corpus: "1h"). Nothing here reads it.
    prompt_cache_requested: Annotated[str | None, Field(alias="promptCacheRequested")] = None
    # Claude Code 2.1.319 reports how long the input of a tool call took to
    # stream (corpus: 341, on a tool call reply). Nothing here reads it.
    tool_input_stream_ms: Annotated[int | float | None, Field(alias="toolInputStreamMs")] = None
    # Claude Code 2.1.319 marks a synthetic error reply that has no tool call
    # (corpus: true, on "Login expired" replies). `isApiErrorMessage` already
    # marks the reply, so nothing here reads it.
    failed_response_had_no_tool_call: Annotated[bool | None, Field(alias="failedResponseHadNoToolCall")] = None
    # Claude Code 2.1.325 names who made the reply (corpus: "model", also on
    # "Login expired" replies). Claude Code 2.1.330 also writes "other" on the
    # synthetic "No response requested." reply that it adds when it resumes a
    # session that stopped after an interrupt (live, 2026-11-23: 2 records).
    # The binary can also write "input" (a reply that came from the input) and
    # "other" on a reply of an imported session (model
    # "claude-export-import"). Such a reply is not a model reply, so this
    # model refuses "input", and refuses "other" on a reply that is not
    # synthetic. Nothing here reads the key.
    made_by: Annotated[ReplyMaker | None, Field(alias="madeBy")] = None
    # Claude Code 2.1.328 or earlier writes a synthetic error reply when the
    # stream of a reply stops, and names the cause (first seen in the 2.1.330
    # e2e when the computer slept: "stream_suspended"). The binary can also
    # write "watchdog", "timed_out", "server_error", "malformed_stream",
    # "stream_truncated", "network_down" and "stale_connection". With
    # "server_error" it adds the API error. When the stream watchdog stops a
    # reply, it marks the reply. `isApiErrorMessage` already marks the reply,
    # so nothing here reads these keys.
    stream_cut_cause: Annotated[str | None, Field(alias="streamCutCause")] = None
    stream_cut_error: Annotated[ForeignMetadata | None, Field(alias="streamCutError")] = None
    stream_watchdog_gave_up: Annotated[bool | None, Field(alias="streamWatchdogGaveUp")] = None
    # Claude Code 2.1.328 or earlier gives the local time that it sent with
    # the request of a reply, when the model uses per-turn timing (for
    # example "2026-11-23T11:12:28+08:00"). It also marks an error reply that
    # a resend cannot repair, for example a billing error (true). The binary
    # writes both, but no live record and no e2e record has them yet. Nothing
    # here reads them.
    per_turn_timing: Annotated[str | None, Field(alias="perTurnTiming")] = None
    resend_cannot_cure: Annotated[bool | None, Field(alias="resendCannotCure")] = None
    # Claude Code 2.1.334 marks a Write or ExitPlanMode call that names the
    # plan file of the session, and tells where the file is (corpus:
    # "in_default_directory"; the binary also writes "in_project"). Nothing
    # here reads it.
    names_plan_file: Annotated[str | None, Field(alias="namesPlanFile")] = None
    # Claude Code 2.1.336 adds a flag to a reply block (live: true, on two
    # empty thinking blocks). Its name tells that the block stays when the
    # stream of the reply stops. Nothing here reads it.
    stays_if_reply_is_cut: Annotated[bool | None, Field(alias="staysIfReplyIsCut")] = None

    @model_validator(mode="after")
    def _made_by_model_or_claude_code(self) -> Self:
        """Refuse a reply of another maker, except a synthetic reply of Claude Code.

        Returns:
            The record.

        Raises:
            ValueError: If `madeBy` is "other" on a reply that is not synthetic.

        """
        model = None if self.message is None else self.message.model
        if self.made_by == ReplyMaker.OTHER and model != SYNTHETIC_MODEL_ID:
            message = 'madeBy "other" is known only on a synthetic reply'
            raise ValueError(message)
        return self


class SystemRecord(BaseModel):
    """Represent system record.

    A `type=system` record, of any `subtype` — one model shared by every
        subtype (corpus: `stop_hook_summary`, `turn_duration`, `away_summary`,
        `local_command`, `compact_boundary`, `informational`,
        `model_consent_fallback`, `model_refusal_fallback`, `bridge_status`), each
        of which uses a subset of the union of fields below. parse_line() reads
        `subtype` first and only two of these carry content this package acts on
        (`compact_boundary`'s `compactMetadata`, `away_summary`/plain `content`).
    """

    model_config = FOREIGN
    type: Literal["system"] = "system"
    subtype: str | None = None
    content: str | None = None
    compact_metadata: Annotated[CompactMetadata | None, Field(alias="compactMetadata")] = None
    uuid: str | None = None
    parent_uuid: Annotated[str | None, Field(alias="parentUuid")] = None
    logical_parent_uuid: Annotated[str | None, Field(alias="logicalParentUuid")] = None
    external_session_id: Annotated[str | None, Field(alias="sessionId")] = None
    session_id: ClaudeCodeSessionId | None = None
    timestamp: str | None = None
    cwd: str | None = None
    git_branch: Annotated[str | None, Field(alias="gitBranch")] = None
    entrypoint: str | None = None
    slug: str | None = None
    user_type: Annotated[str | None, Field(alias="userType")] = None
    version: str | None = None
    agent_id: Annotated[str | None, Field(alias="agentId")] = None
    is_sidechain: Annotated[bool | None, Field(alias="isSidechain")] = None
    # Claude Code 2.1.337: see `ToolLimits`.
    tool_limits: Annotated[ToolLimits | None, Field(alias="toolLimits")] = None
    is_meta: Annotated[bool | None, Field(alias="isMeta")] = None
    level: str | None = None
    # Claude Code 2.1.334 names the kind of an informational notice (live,
    # 2026-12-02: "auto_compact_window", on the notice that auto mode now
    # compacts near 400k tokens). Nothing here reads it.
    tag: str | None = None
    tool_use_uppercase_id: Annotated[str | None, Field(alias="toolUseID")] = None
    tool_use_id: Annotated[str | None, Field(alias="toolUseId")] = None
    stop_reason: Annotated[str | None, Field(alias="stopReason")] = None
    has_output: Annotated[bool | None, Field(alias="hasOutput")] = None
    hook_additional_context: Annotated[tuple[str, ...] | None, Field(alias="hookAdditionalContext")] = None
    hook_count: Annotated[int | None, Field(alias="hookCount")] = None
    hook_errors: Annotated[tuple[str, ...] | None, Field(alias="hookErrors")] = None
    # Claude Code 2.1.327 gives on a `stop_hook_summary` record the positions
    # in `hookErrors` of the errors that come from a hook that failed (corpus:
    # []). Claude Code writes only integers of 0 or more. Nothing here reads it.
    failed_hook_error_indexes: Annotated[tuple[int, ...] | None, Field(alias="failedHookErrorIndexes")] = None
    hook_infos: Annotated[tuple[HookSummaryInfo, ...] | None, Field(alias="hookInfos")] = None
    prevent_continuation: Annotated[bool | None, Field(alias="preventContinuation")] = None
    prevented_continuation: Annotated[bool | None, Field(alias="preventedContinuation")] = None
    duration_ms: Annotated[int | float | None, Field(alias="durationMs")] = None
    message_count: Annotated[int | None, Field(alias="messageCount")] = None
    pending_background_agent_count: Annotated[int | None, Field(alias="pendingBackgroundAgentCount")] = None
    choice: str | None = None
    fallback_model: Annotated[str | None, Field(alias="fallbackModel")] = None
    original_model: Annotated[str | None, Field(alias="originalModel")] = None
    persisted_as_default: Annotated[bool | None, Field(alias="persistedAsDefault")] = None
    api_refusal_category: Annotated[str | None, Field(alias="apiRefusalCategory")] = None
    api_refusal_explanation: Annotated[str | None, Field(alias="apiRefusalExplanation")] = None
    direction: str | None = None
    refused_user_message_uuid: Annotated[str | None, Field(alias="refusedUserMessageUuid")] = None
    # Claude Code 2.1.309 tells on a `model_refusal_fallback` record how long
    # the fallback model answers and which records it takes back (corpus:
    # "session", []). Nothing here reads them.
    scope: str | None = None
    retracted_message_uuids: Annotated[list[str] | None, Field(alias="retractedMessageUuids")] = None
    request_id: Annotated[str | None, Field(alias="requestId")] = None
    trigger: str | None = None
    url: str | None = None
    # Claude Code 2.1.x names the local command that a `local_command` record ran
    # (corpus: {"command": "rename", "args": "<title>"}).
    command_run: Annotated[ForeignMetadata | None, Field(alias="commandRun")] = None
