# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the vulture-allowlist module."""
# Vulture allowlist — names reached by a protocol, never by a caller in this
# repo. Permanent: every entry below is a framework/stdlib contract, not debt.
# Product code has no dead-code baseline.
#
# Nothing here is imported or executed; vulture parses the file and counts each
# name as one use. Framework CALL SITES that ride a decorator (FastAPI routes,
# pydantic validators) are handled by --ignore-decorators in the Makefile.

# http.server dispatches these by name on the handler class.
_.log_message
_.do_POST

# Watchdog calls this method when it receives a file-system event.
_.on_any_event

# The watchdog 6.0.0 FSEvents C callback calls this emitter method, and the
# watchdog emitter reads these flags of each native change by name
# (core/fsevents_observer.py).
_.events_callback
_.is_root_changed
_.is_created
_.is_removed
_.is_inode_meta_mod
_.is_renamed
_.is_modified
_.is_owner_change
_.is_xattr_mod

# The test application and the frontend fixture server step the engine and
# reaction loops one pass at a time; the daemon drains them.
_.tick

# Uvicorn's server calls this method between its start and its stop, and
# its protocols read the headers from this state.
_.main_loop
_.server_state

# Pydantic reads these observed harness fields during JSON validation.
# They preserve the strict foreign record contract, even without a projection.
_.old_cwd
_.new_cwd
_.parent_file_path
_.mcp_meta
_.codex_error_info
_.api_block_index
_.forked_from_ordinal_exclusive
_.root_turn_id
_.guardian_history
_.compaction_response_id
_.latest_token_usage_record
_.turn_token_usage
_.thread_token_usage

# The type checker reads these names in quoted typing.cast arguments.
# Vulture does not parse those type strings as references.
SingletonProvider
RecordTranslator
RecordTailTranslator
ShellResultTranslator
_NotifierOperations

# HTTPServer.server_bind() assigns them; the stdlib reads them back.
_.server_name
_.server_port

# sqlite3.Connection attribute — set to shape rows, never read by us.
_.row_factory

# shlex.shlex reads this attribute when it splits a command into shell words
# (the status line in harness/impl/claude_code/install.py).
_.whitespace_split

# SQLite reads each PackageValues tuple by position in catalog executemany.
# These named fields document those columns; the driver does not use attributes.
PackageValues.issue_code
PackageValues.issue_detail

# inspect/FastAPI contract: `singleton` rewrites the signature the framework
# reads off a provider, so the attribute is assigned here and read by
# `inspect.signature` — never by a caller of ours.
_.__signature__

# The account pair a launched CLI carries in its environment. Read by a program
# that CANNOT import this one — `client/_http.py`, which imports nothing of ours
# by design — so the only reference inside the import graph is the module that
# owns the concept and validates what comes back.
# tests/test_canonical_clients.py::test_the_http_module_matches_the_daemon pins the two
# copies to each other, so this is a contract with a reader, not dead code.
SLUG_VARIABLE
LABEL_VARIABLE

# --- response-model fields reached only by serialization ------------------------
# Each of these is a frozen-dataclass field the browser reads, carried out by
# `dashboard.render.serialize.json_ready`'s `getattr(value, field.name)` fan-out.
# Vulture cannot follow that, and the three below stopped looking used only
# because the last non-serialization reader of the NAME went away with the code
# this refactor deleted. They belong here rather than in the shrink-only
# baseline: a serialized field is a framework contract, not debt.
new_session_drafts  # dashboard/services/preferences.py
error_id  # audit/models.py
completed  # api/sessiondata GoalResponse; read by HTTP model serialization
is_image  # UploadResponse; serialized by FastAPI for the composer.
control_names  # HarnessDescriptionResponse; serialized for the control menu.
supports_terminal_input  # HarnessDescriptionResponse; serialized for the composer.
recorded  # RecordedResponse; serialized for telemetry clients.
request_options  # RateLimitsRequest; Pydantic serializes this field as params.

# FastAPI serializes these exact extension-state fields. Private-daemon HTTP
# tests read both fields; they are not unused host service methods.
ExtensionRuntimeResponse.committed_packages
ExtensionRuntimeResponse.requested
SettingsSnapshot.lifecycle_revision  # Serialized in settings GET; used by checked client edits.

# The lifecycle mapper selects these enums by value. Pydantic publishes every
# member in OpenAPI and JSON. test_lifecycle_http_vocabulary checks exact host
# parity and serialization. Keep these roots separate from pending host work.
RuntimePhase.PREPARING
RuntimePhase.AWAITING_BOUNDARY
RuntimePhase.CLOSING
RuntimePhase.CLOSED
LifecycleKind.ENABLE
LifecycleKind.DISABLE
LifecycleKind.RELOAD
LifecycleKind.RESTORE
AdmissionStatus.REPLAYED

# `notify/presence.py`'s RouteDecision/RouteCandidate: read whole by
# `dataclasses.asdict(decision)` (notify/notifier.py, the `notify-route`
# audit row) rather than by field name, so vulture never sees the read.
age_s  # RouteCandidate
target_label  # RouteDecision
subscription_count  # RouteDecision

# anyio's capacity limiter: we ASSIGN the pool size the policy asked for and
# anyio reads it back when it hands out worker threads (api/app.py's lifespan).
# The only reference of ours is the assignment, which is what a framework
# attribute looks like from inside our own graph.
_.total_tokens

# Naming jobs are invoked through the repository Protocol. Vulture keeps the
# concrete and Protocol declarations separate from those attribute call sites,
# even though mypy verifies both implementations against the same contract.
_.enqueue
_.register_running
_.claim_next
_.complete
_.fail

# The session renamer calls this method through the terminal Protocol.
_.rename_session_tab

# pydantic's own config attribute (harness/impl/codex/canonical/records.py,
# harness/impl/codex/usage.py): pydantic's metaclass reads `model_config` off
# every BaseModel subclass to build its validator. We only ever ASSIGN it —
# the same "framework attribute" shape as `_.total_tokens` above.
_.model_config
client_info  # codex usage JSON-RPC request field, read by pydantic serialization
jsonrpc  # codex usage JSON-RPC envelope field, read by pydantic serialization
account_name  # Claude status-line field read by pydantic serialization
input_text  # harness input audit field read by Pydantic serialization
external_session_id  # strict Claude transcript alias checked by Pydantic

# Closed boundary and audit models. These fields are read by Pydantic when it
# writes JSON or by the remote API that reads that JSON.
why  # rejected input and pane-command audit detail
rate  # dictation audit rate
payload_base64  # raw-event audit output
payload_bytes  # harness audit input size
payload_byte_length  # RawEventAuditResponse; read by the diagnostics JSON serialization
canonical_event_count  # RawEventAuditResponse; read by the diagnostics JSON serialization
ttl_seconds  # Deepgram grant response
control  # control audit gesture name
ms  # control audit duration
channel  # notification retraction audit
age_seconds  # notification retraction audit
retractable  # Telegram send audit
typ  # VAPID JWT header
alg  # VAPID JWT header
exp  # VAPID JWT claim
no_response  # kitty remote-control request

# The terminal resolver calls each plug-in detector by its required exported
# name. The call uses importlib because plug-ins are directory extensions.
detect_plugin

# FileMarker is compared as one dataclass value. Dataclass equality reads these
# generated fields, which static name analysis cannot see.
inode  # harness/file_tail.py FileMarker
modified_at  # harness/file_tail.py FileMarker

# --- FOREIGN payload fields validated but never read -----------------------
# harness/impl/codex/canonical/records.py / usage.py declare codex's OWN JSON
# shapes with `extra="forbid"` so an unrecognised field fails translation
# (TASKS.md, the owner's 2026-08-21 decision) — which means every field codex
# actually sends must be declared, not only the ones our own logic reads. Each
# name below is a REAL field of a foreign record with no reader today: kept
# for the day one exists, not debt to pay down.
window_minutes  # records.py RateLimitWindow
plan_type  # records.py RateLimitsBlock
originator  # records.py SessionMetaPayload
item_id  # records.py CommandCompletedRecord (the codex item's own id)

# The same shape, all found by fixing the live e2e drift (a real codex
# session's rollout carries these; test-drift's kept-dir interpretations
# named each one) — declared to keep `extra="forbid"`, not read by anything.
rate_limit_reached_type  # records.py RateLimitsBlock
spend_control_reached  # records.py RateLimitsBlock
limit_id  # records.py RateLimitsBlock
limit_name  # records.py RateLimitsBlock
individual_limit  # records.py RateLimitsBlock
credits  # records.py RateLimitsBlock
has_credits  # records.py RateLimitCredits
unlimited  # records.py RateLimitCredits
balance  # records.py RateLimitCredits
cache_write_input_tokens  # records.py TokenUsageBlock
reasoning_output_tokens  # records.py TokenUsageBlock
thread_id  # records.py GoalBlock / ThreadGoalUpdatedPayload
collaboration_mode_kind  # records.py TaskStartedPayload
duration_ms  # records.py TaskCompletePayload / TurnAbortedPayload
time_to_first_token_ms  # records.py TaskCompletePayload
developer_instructions  # records.py CollaborationModeSettings / TurnContextPayload
model_provider_id  # records.py ThreadSettingsBlock
service_tier  # records.py ThreadSettingsBlock
approval_policy  # records.py ThreadSettingsBlock / TurnContextPayload
approvals_reviewer  # records.py ThreadSettingsBlock / TurnContextPayload
personality  # records.py ThreadSettingsBlock / TurnContextPayload
reasoning_summary  # records.py ThreadSettingsBlock
active_permission_profile  # records.py ThreadSettingsBlock
permission_profile  # records.py ThreadSettingsBlock / TurnContextPayload
secs  # records.py DurationBlock
nanos  # records.py DurationBlock
parsed_cmd  # records.py CommandExecutionItem
current_date  # records.py TurnContextPayload
timezone  # records.py TurnContextPayload
sandbox_policy  # records.py TurnContextPayload
user_instructions  # records.py TurnContextPayload
truncation_policy  # records.py TurnContextPayload
realtime_active  # records.py TurnContextPayload
file_system_sandbox_policy  # records.py TurnContextPayload
workspace_roots  # records.py TurnContextPayload
comp_hash  # records.py TurnContextPayload
multi_agent_version  # records.py TurnContextPayload / SessionMetaPayload
multi_agent_mode  # records.py TurnContextPayload
trigger_turn  # records.py InterAgentCommunicationMetadataPayload
first_window_id  # records.py CompactedPayload
window_number  # records.py CompactedPayload
commit_hash  # records.py SessionMetaGit
repository_url  # records.py SessionMetaGit
cli_version  # records.py SessionMetaPayload
model_provider  # records.py SessionMetaPayload
base_instructions  # records.py SessionMetaPayload
history_mode  # records.py SessionMetaPayload
history_base  # records.py SessionMetaPayload
end_ordinal_exclusive  # records.py SessionMetaHistoryBase
end_byte_offset  # records.py SessionMetaHistoryBase
git  # records.py SessionMetaPayload
dynamic_tools  # records.py SessionMetaPayload
agent_nickname  # records.py SessionMetaPayload / ThreadSpawn
agent_role  # records.py ThreadSpawn
forked_from_id  # records.py SessionMetaPayload
subagent_history_start_ordinal  # records.py SessionMetaPayload
runtime_workspace_roots  # records.py SessionMetaPayload Codex 0.156 field
root_turn_id  # records.py TaskStartedPayload Codex 0.156 field
disabled_plugin_ids  # records.py TurnContextPayload Codex 0.156 field
replacement_history_metadata  # records.py CompactedPayload Codex 0.156 field
encrypted_content  # records.py ReasoningPayload
namespace  # records.py FunctionCallPayload
images  # records.py UserMessagePayload
local_images  # records.py UserMessagePayload
text_elements  # records.py UserMessagePayload
audio  # records.py UserMessagePayload
local_audio  # records.py UserMessagePayload
memory_citation  # records.py AgentMessagePayload
results  # records.py WebSearchEndPayload
completed_at_ms  # records.py ItemCompletedPayload
thread_id  # records.py ItemCompletedPayload
create_time  # records.py ChatMessageMetadata
sender_thread_id  # records.py CollabAgentToolCallItem
receiver_thread_ids  # records.py CollabAgentToolCallItem
receiver_agents  # records.py CollabAgentToolCallItem
agents_states  # records.py CollabAgentToolCallItem
image_url  # records.py ContentPart
queries  # records.py WebSearchAction / WebSearchCallAction
author  # records.py CompactedHistoryItem
retained_context  # records.py CompactedPayload foreign metadata
workdir  # records.py ExecArguments
yield_time_ms  # records.py ExecArguments / StdinArguments
max_output_tokens  # records.py ExecArguments / StdinArguments
tty  # records.py ExecArguments
login  # records.py ExecArguments
sandbox_permissions  # records.py ExecArguments
justification  # records.py ExecArguments
prefix_rule  # records.py ExecArguments

# A TypedDict field read only through dict-literal construction and ["check"]
# subscripts (askdialog_screen.rows / its dialog callers) — the ANNOTATION is
# the only bare-name mention, which is what an unused variable looks like to
# vulture. The field is the checkbox state the multi-select dialog reads.
check  # harness/impl/claude_code/controls/askdialog_screen.py Row

# Three more TypedDict fields with the same shape as `check` above: the typed
# migration gave dict-shaped returns their real field types, and each field's
# only bare-name mention is its annotation — readers go through ["…"]
# subscripts and dict literals, which vulture cannot connect to the name.
access_token  # dashboard/dictate.py GrantResponse
alias  # harness/impl/claude_code/account.py AccountRecord
decided  # harness/impl/claude_code/controls/plandialog.py Decided

# harness/impl/claude_code/canonical/records.py — the Claude Code transcript/
# hook/tool-call FOREIGN models. Every name below is a declared, corpus-
# observed field nothing in this package reads (the same "declared as far as
# reality allows, not only as far as a reader needs" stance codex's own
# records.py section above takes): `extra="forbid"` demands them of every
# record Claude Code actually sends, not only the ones a translator uses.
caller  # ToolUseBlock / ToolCallNative
is_error  # ToolResultBlock
thinking  # ThinkingBlock
from_  # FallbackBlock / Origin
stop_reason  # MessageObject
stop_sequence  # MessageObject
stop_details  # MessageObject
container  # MessageObject
context_management  # MessageObject
diagnostics  # MessageObject
input_transformations  # MessageObject Claude 2.1 field
output_config  # MessageObject Claude 2.1.300 field
sender_task_id  # Origin
parent_uuid  # UserRecord / AssistantRecord / SystemRecord / AttachmentRecord
session_id  # UserRecord / AssistantRecord / SystemRecord / AttachmentRecord / TitleRecord
git_branch  # UserRecord / AssistantRecord / SystemRecord
entrypoint  # UserRecord / AssistantRecord / SystemRecord
user_type  # UserRecord / AssistantRecord / SystemRecord
agent_id  # UserRecord / AssistantRecord / SystemRecord
is_sidechain  # UserRecord / AssistantRecord / SystemRecord / AttachmentRecord
is_visible_in_transcript_only  # UserRecord
permission_mode  # UserRecord
prompt_id  # UserRecord
prompt_source  # UserRecord
source_tool_assistant_uuid  # UserRecord
source_tool_use_id  # UserRecord
tool_denial_kind  # UserRecord
turn_companion  # UserRecord
user_feedback  # UserRecord
image_paste_ids  # UserRecord
queue_skip_attachments  # UserRecord task-notification delivery flag
turn_origin  # UserRecord Claude 2.1 field
queue_priority  # UserRecord Claude 2.1 goal check-in field
turn_position  # UserRecord Claude 2.1.284 field
turn_index  # TurnPosition Claude 2.1.284 field
producer  # Origin Claude 2.1.284 notification field
rendered_role  # AttachmentRecord Claude 2.1.285 field
fallback_credit  # MessageUsage Claude 2.1.285 field
delivery_id  # QueuedCommandAttachment / QueueOperationRecord Claude 2.1.287 field
command_uuid  # QueueOperationRecord Claude 2.1.287 field
thinking_duration_ms  # AssistantRecord Claude 2.1.287 field
truncated_after_output  # AssistantRecord Claude 2.1.287 field
run_id  # Origin / QueuedCommandAttachment Claude 2.1.294 field
reminder_id  # QueuedCommandAttachment Claude 2.1.296 field
tools_used_delta  # QueuedCommandAttachment Claude 2.1.312 field
row_source  # UserRecord / QueuedCommandAttachment Claude 2.1.331 field
typed  # QueuedCommandAttachment Claude 2.1.336 field
repeats_compact_summary  # UserRecord Claude 2.1.294 field
requested_model  # AssistantRecord Claude 2.1.295 field
thinking_display  # AssistantRecord Claude 2.1.296 field
prompt_cache_requested  # AssistantRecord Claude 2.1.318 field
tool_input_stream_ms  # AssistantRecord Claude 2.1.319 field
failed_response_had_no_tool_call  # AssistantRecord Claude 2.1.319 field
made_by  # AssistantRecord Claude 2.1.325 field
stream_cut_cause  # AssistantRecord Claude 2.1.330 e2e field
stream_cut_error  # AssistantRecord Claude 2.1.330 e2e field
stream_watchdog_gave_up  # AssistantRecord Claude 2.1.330 e2e field
per_turn_timing  # AssistantRecord Claude 2.1.330 binary field
resend_cannot_cure  # AssistantRecord Claude 2.1.330 binary field
api_error_params  # AssistantRecord Claude 2.1.296 field
request_ref  # AssistantRecord Claude 2.1.300 field
usage_limit_note  # UserRecord Claude 2.1.296 field
queue_skip_slash_commands  # UserRecord Claude 2.1.299 field
joined_notice_lengths  # UserRecord Claude 2.1.301 field
joined_notice_own  # UserRecord Claude 2.1.301 field
joined_notice_run_ids  # UserRecord Claude 2.1.301 field
sandboxed  # UserRecord Claude 2.1.307 field
holds_persons_words  # UserRecord Claude 2.1.325 field
tool_denial_before_run  # UserRecord Claude 2.1.326 field
hook_text  # UserRecord Claude 2.1.331 field
hook_text_lead  # UserRecord Claude 2.1.331 field
turn_prompt_id  # UserRecord Claude 2.1.331 field
sent_at_ms  # UserRecord Claude 2.1.332 field
mcp_call_not_read_only  # UserRecord Claude 2.1.330 field
executed_input  # UserRecord Claude 2.1.333 field
tool_result_screened  # UserRecord Claude 2.1.333 field
tool_result_file_refusal  # UserRecord Claude 2.1.334 field
names_plan_file  # AssistantRecord Claude 2.1.334 field
tool_call_ended  # UserRecord Claude 2.1.339 field
own_note  # UserRecord Claude 2.1.339 field
tool_limits  # User, Assistant, System and Attachment records Claude 2.1.337 field
disallowed_tools  # ToolLimits Claude 2.1.337 field
stays_if_reply_is_cut  # AssistantRecord Claude 2.1.336 field
tool_result_remedy  # UserRecord Claude 2.1.333 or earlier field
tool_result_typed_command  # UserRecord Claude 2.1.333 or earlier field
refused_message_id  # UserRecord Claude 2.1.309 field
queue_transcript_only  # UserRecord Claude 2.1.299 field
is_aborted_mid_stream  # AssistantRecord
is_api_error_message  # AssistantRecord
api_error_status  # AssistantRecord
error_details  # AssistantRecord
request_id  # AssistantRecord / SystemRecord
attribution_agent  # AssistantRecord
attribution_plugin  # AssistantRecord
attribution_skill  # AssistantRecord
quota_limits  # AssistantRecord
per_turn_effort  # AssistantRecord foreign field
native_tool_inputs  # AssistantRecord foreign field
native_ingest_context  # AssistantRecord foreign field
advisor_model  # AssistantRecord Claude 2.1 field
logical_parent_uuid  # SystemRecord
tool_use_uppercase_id  # SystemRecord
tool_use_id  # SystemRecord / AgentMetaFile
stop_reason  # SystemRecord
has_output  # SystemRecord
hook_additional_context  # SystemRecord
hook_count  # SystemRecord
hook_errors  # SystemRecord
failed_hook_error_indexes  # SystemRecord Claude 2.1.327 field
command_run  # SystemRecord Claude 2.1 field
hook_infos  # SystemRecord
prevent_continuation  # SystemRecord
prevented_continuation  # SystemRecord
duration_ms  # SystemRecord / GoalStatusAttachment
message_count  # SystemRecord
pending_background_agent_count  # SystemRecord
session_title  # HookPayload
mcp_server  # HookPayload Claude 2.1 field

# terminal/models/values.py WindowInfo is built from the terminal protocol.
# Consumers use the tab-level focus values. This native pane-level field stays
# in the closed terminal shape and is read through dataclass serialization.
is_active_in_tab
fallback_model  # SystemRecord
original_model  # SystemRecord
persisted_as_default  # SystemRecord
api_refusal_category  # SystemRecord
api_refusal_explanation  # SystemRecord
direction  # SystemRecord
refused_user_message_uuid  # SystemRecord
scope  # SystemRecord Claude 2.1.309 field
retracted_message_uuids  # SystemRecord Claude 2.1.309 field
trigger  # SystemRecord / HookPayload
iterations  # GoalStatusAttachment
sentinel  # GoalStatusAttachment
source_uuid  # QueuedCommandAttachment
human_turn  # QueuedCommandAttachment Claude 2.1 field
old_string  # FileArguments
new_string  # FileArguments
replace_all  # FileArguments
offset  # FileArguments
max_results  # SearchArguments
allowed_domains  # SearchArguments
discard_changes  # WorktreeArguments
team_name  # AssignmentArguments / HookPayload
isolation  # AssignmentArguments
annotations  # QuestionArguments
plan_file_path  # PlanArguments
backgrounded_by_user  # ToolResponse
agent_transcript_path  # HookPayload
permission_mode  # HookPayload
head_uuid  # PreservedCompactSegment
anchor_uuid  # PreservedCompactSegment / PreservedCompactMessages
tail_uuid  # PreservedCompactSegment
uuids  # PreservedCompactMessages
all_uuids  # PreservedCompactMessages
post_tokens  # CompactMetadata
cumulative_dropped_tokens  # CompactMetadata
pre_compact_discovered_tools  # CompactMetadata
preserved_segment  # CompactMetadata
preserved_messages  # CompactMetadata
pre_compact_organizations  # CompactMetadata
pre_compact_organizations_cover_start  # CompactMetadata
file_path  # ToolResponseFile
num_lines  # ToolResponseFile
start_line  # ToolResponseFile
total_lines  # ToolResponseFile
original_width  # ToolResponseImageDimensions
original_height  # ToolResponseImageDimensions
display_width  # ToolResponseImageDimensions
display_height  # ToolResponseImageDimensions
truncated_by_token_cap  # ToolResponseFile
original_size  # ToolResponseFile
dimensions  # ToolResponseFile
token_budget  # codex GoalArguments
tool_calls  # HookPayload
is_interrupt  # HookPayload
stop_hook_active  # HookPayload
last_assistant_message  # HookPayload
seconds_since_last_response  # HookPayload
context_tokens  # HookPayload
prompt_cache_likely_expired  # HookPayload
estimated_cache_write_usd  # HookPayload
background_tasks  # HookPayload
session_crons  # HookPayload
final  # HookPayload
notification_type  # HookPayload
permission_suggestions  # HookPayload
custom_instructions  # HookPayload
compact_summary  # HookPayload
load_reason  # HookPayload
memory_type  # HookPayload
teammate_name  # HookPayload
task_subject  # HookPayload
task_description  # HookPayload
agent_type  # AgentMetaFile
custom_agent_type  # AgentMetaFile
is_built_in  # AgentMetaFile Claude 2.1.306 field
picked_effort_model  # AgentMetaFile Claude 2.1.317 field
model_not_named  # AgentMetaFile Claude 2.1.331 field
is_fork  # AgentMetaFile
parent_agent_id  # AgentMetaFile
plan_mode_required  # AgentMetaFile
rendered_in_human_turn  # AttachmentRecord
request_non_interactive  # AgentMetaFile
request_shape  # AgentMetaFile
spawned_agent_type  # AgentMetaFile
launched_with_defaults  # AgentMetaFile Claude 2.1.300 field
spawned_with_worktree  # AgentMetaFile
spawn_depth  # AgentMetaFile
stopped_by_user  # AgentMetaFile
team_name  # AgentMetaFile
worktree_branch  # AgentMetaFile
worktree_cleanly_removed  # AgentMetaFile
worktree_path  # AgentMetaFile
active_form  # TaskFile
blocked_by  # TaskFile
prompt_text  # HookSummaryInfo
limit_dollars  # Claude live usage foreign response
used_dollars  # Claude live usage foreign response
remaining_dollars  # Claude live usage foreign response
is_enabled  # Claude live usage foreign response
monthly_limit  # Claude live usage foreign response
used_credits  # Claude live usage foreign response
currency  # Claude live usage foreign response
decimal_places  # Claude live usage foreign response
disabled_reason  # Claude live usage foreign response
user_disabled  # Claude live usage foreign response
spend_limit_reached  # Claude live usage foreign response
credits_ever_enabled  # Claude live usage foreign response
daily  # Claude live usage foreign response
weekly  # Claude live usage foreign response
surface  # Claude live usage foreign response
severity  # Claude live usage foreign response
amount_minor  # Claude live usage foreign response
exponent  # Claude live usage foreign response
used  # Claude live usage foreign response
cap  # Claude live usage foreign response
auto_reload  # Claude live usage foreign response
disclaimer  # Claude live usage foreign response
can_purchase_credits  # Claude live usage foreign response
can_toggle  # Claude live usage foreign response
seven_day_oauth_apps  # Claude live usage foreign response
seven_day_opus  # Claude live usage foreign response
seven_day_sonnet  # Claude live usage foreign response
seven_day_cowork  # Claude live usage foreign response
seven_day_omelette  # Claude live usage foreign response
tangelo  # Claude live usage foreign response
iguana_necktie  # Claude live usage foreign response
omelette_promotional  # Claude live usage foreign response
nimbus_quill  # Claude live usage foreign response
cinder_cove  # Claude live usage foreign response
amber_ladder  # Claude live usage foreign response
extra_usage  # Claude live usage foreign response
spend  # Claude live usage foreign response
member_dashboard_available  # Claude live usage foreign response
total_cost_usd  # Claude live usage foreign response
total_api_duration_ms  # Claude live usage foreign response
total_duration_ms  # Claude live usage foreign response
total_lines_added  # Claude live usage foreign response
total_lines_removed  # Claude live usage foreign response
model_usage  # Claude live usage foreign response
pct  # Claude live usage foreign response
request_count  # Claude live usage foreign response
behaviors  # Claude live usage foreign response
agents  # Claude live usage foreign response
mcp_servers  # Claude live usage foreign response
week  # Claude live usage foreign response
rate_limits_available  # Claude live usage foreign response
has_credits  # Codex rate-limit foreign response
limit_id  # Codex rate-limit foreign response
limit_name  # Codex rate-limit foreign response
individual_limit  # Codex rate-limit foreign response
spend_control_reached  # Codex rate-limit foreign response
rate_limit_reached_type  # Codex rate-limit foreign response
resetType  # Codex rate-limit foreign response
grantedAt  # Codex rate-limit foreign response
expiresAt  # Codex rate-limit foreign response
availableCount  # Codex rate-limit foreign response
rateLimitsByLimitId  # Codex rate-limit foreign response
rateLimitResetCredits  # Codex rate-limit foreign response
tokens_used  # Codex goal foreign response
time_used_seconds  # Codex goal foreign response
created_at  # Codex goal foreign response
updated_at  # Codex goal foreign response
content_item_kinds  # Codex chat metadata foreign response
supports_native_initial_naming  # HarnessInfo capability field
thinking_tokens  # UsageOutputTokensDetails
web_search_requests  # UsageServerToolUse
web_fetch_requests  # UsageServerToolUse
ephemeral_1h_input_tokens  # UsageCacheCreation
ephemeral_5m_input_tokens  # UsageCacheCreation
output_tokens_details  # MessageUsage
server_tool_use  # MessageUsage
cache_creation  # MessageUsage / UsageIteration
inference_geo  # MessageUsage
speed  # MessageUsage
screen_error  # TerminalWindowDiagnosticResponse
tool_name  # Claude PermissionRule foreign field
rule_content  # Claude PermissionRule foreign field
attribution_mcp_server  # Claude AssistantRecord foreign field
attribution_mcp_tool  # Claude AssistantRecord foreign field

# Pydantic serializes these Python-side names through their camelCase aliases;
# the receiver reads the JSON names, so no Python attribute read exists here.
permission_decision  # HookSpecificOutput.permissionDecision
updated_input  # HookSpecificOutput.updatedInput
hook_specific_output  # HookReply.hookSpecificOutput
updated_permissions  # ChromePermissionDecision.updatedPermissions

# --- StrEnum members reached only by validation/serialization -------------------
# A closed vocabulary's member is a complete listing of what a stored value or a
# wire field may BE, not a set of branches our own code has to take — pydantic
# constructs the member from a stored or posted string, and a member nothing
# ever branches on by name is still a real, round-tripped value. Framework
# contract, not debt, the same reasoning as the response-model fields above.
AUTOMATIC_FALLBACK  # domain/values.py ModelChangeReason
ERROR  # domain/values.py ProgressStream
ACTOR  # domain/values.py UsageScope
TURN  # domain/values.py UsageScope
OPERATION  # domain/values.py UsageScope
VERBOSE  # domain/preferences.py ViewMode
FOCUS  # domain/preferences.py ViewMode
ANSWER  # AnswerDecision, OptimisticActionKind (harness/models/controls.py, api/telemetry)
ENV  # harness/impl/claude_code/call_nodes.py ProgramWrapper, read by a membership test
NOHUP  # harness/impl/claude_code/call_nodes.py ProgramWrapper, read by a membership test
TRANSPORT  # api/telemetry/models/client_failure_request.py ClientFailureKind
HTTP  # api/telemetry/models/client_failure_request.py ClientFailureKind
COMPOSER  # api/telemetry/models/optimistic_action_request.py OptimisticActionKind
CLOSE  # api/telemetry/models/optimistic_action_request.py OptimisticActionKind
SHOWN  # api/telemetry/models/optimistic_action_request.py OptimisticActionPhase
RECONCILED  # api/telemetry/models/optimistic_action_request.py OptimisticActionPhase
DROPPED  # api/telemetry/models/optimistic_action_request.py OptimisticActionPhase
STALE  # api/telemetry/models/optimistic_action_request.py OptimisticActionPhase
GPT_5_6_SOL  # harness/impl/codex/model.py CodexModel
GPT_5_6_TERRA  # harness/impl/codex/model.py CodexModel
GPT_5_6_LUNA  # harness/impl/codex/model.py CodexModel
GPT_5_5  # harness/impl/codex/model.py CodexModel
GPT_5_4  # harness/impl/codex/model.py CodexModel
GPT_5_4_MINI  # harness/impl/codex/model.py CodexModel
GPT_5_3_CODEX_SPARK  # harness/impl/codex/model.py CodexModel
FABLE  # harness/impl/claude_code/model.py ClaudeCodeModel
OPUS  # harness/impl/claude_code/model.py ClaudeCodeModel
SONNET  # harness/impl/claude_code/model.py ClaudeCodeModel
HAIKU  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_FABLE_FIVE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_FABLE_FIVE_ONE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_OPUS_FIVE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_OPUS_FOUR_EIGHT  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_SONNET_FIVE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_HAIKU_FIVE_FIVE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_HAIKU_FOUR_FIVE  # harness/impl/claude_code/model.py ClaudeCodeModel
CLAUDE_HAIKU_FOUR_FIVE_OCTOBER  # harness/impl/claude_code/model.py ClaudeCodeModel
LOW  # harness/impl/codex/model.py CodexEffort
MEDIUM  # harness/impl/codex/model.py CodexEffort
HIGH  # harness/impl/codex/model.py CodexEffort
XHIGH  # harness/impl/codex/model.py CodexEffort
MAX  # harness/impl/codex/model.py CodexEffort
ULTRA  # harness/impl/codex/model.py CodexEffort
FALLBACK_MESSAGE  # records.py UsageIterationType
ADVISOR_MESSAGE  # records.py UsageIterationType Claude 2.1.296 value
STANDARD  # records.py UsageServiceTier / UsageSpeed
log_directory  # OpenCode2 PluginOptions: serialized as logDirectory for the native plugin.
package  # OpenCode2 PluginPackage: serialized native package reference.
REQUESTED  # domain/extension_jobs.py JobCancelStatus: built by value from the SDK stop status.
NOT_RUNNING  # domain/extension_jobs.py JobCancelStatus: built by value from the SDK stop status.

# Pydantic writes and reads these fields by name: the stored journal header's
# codec discriminator, and the rebuild and reprocessing comparisons that the
# generation and history routes return to clients.
_.codec_version
_.live_records
_.candidate_records
_.equal_records
_.live_entries
_.candidate_entries
_.equal_entries
_.live_facts
_.candidate_facts
WebViewResponse.module_url
WebViewResponse.style_urls
WebViewsResponse.feed_counts
# The health store writes these from SQL rows, and the health route returns them.
HealthState.HEALTHY
HealthState.FAILING
ExtensionHealth.last_failure_where
ExtensionHealth.last_failure_at
ExtensionHealth.last_success_at
# The extension pane (P07-T02) paints a daemon-served terminal view with this;
# until it exists, the client render tests are its only caller.
view_rows
# FastAPI validates the core pane path value against these members.
CorePane.MIRROR
CorePane.SCOREBOARD
# The model runner in inference/, which vulture does not scan, waits for a
# model window to close with this liveness read.
_.window_open

# A Claude SessionEnd hook reason is compared by value (`reason in CliGoesOnReason`).
CliGoesOnReason.CLEAR
CliGoesOnReason.RESUME

# The Claude hook gateway and the hook installer compare event names by value
# (`name in HookEvent`), and the installer writes each member by value.
HookEvent.SESSION_START
HookEvent.USER_PROMPT_SUBMIT
HookEvent.SESSION_END
HookEvent.PRE_TOOL_USE
HookEvent.POST_TOOL_USE
HookEvent.POST_TOOL_USE_FAILURE
HookEvent.PERMISSION_REQUEST
HookEvent.STOP
HookEvent.STOP_FAILURE
HookEvent.SUBAGENT_START
HookEvent.SUBAGENT_STOP
HookEvent.TASK_CREATED
HookEvent.TASK_COMPLETED
HookEvent.PRE_COMPACT
