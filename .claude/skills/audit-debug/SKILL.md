---
name: audit-debug
description: Diagnose a session bug from the canonical event store and the operational audit trail. Use when the user reports a bug in a session (missing messages, a frozen dashboard feed, a session that looks alive but says nothing, a control gesture that did nothing, wrong usage/cost numbers) and gives a session id — or asks to investigate "what happened in session X".
---

# audit-debug — root-cause a session bug from the canonical evidence

Given a session id, reconstruct what happened and name the bug **from evidence, not
guesswork**. Two SQLite stores hold it, and knowing which one answers which question
is most of the skill.

## Where the data is

Both stores live under `~/.local/share/baqylau`, overridable with
`$BAQYLAU_DATA_DIR` or the daemon's own `--data-dir` flag (which sets it).
`core/data.py` owns both paths. A daemon started with `--port`/`--data-dir` is
addressed the same way: `bin/baqylau-dashboard.py status --port N` reports on
THAT one, which is how you triage a second daemon without touching the first. Open them **read-only**
(`file:<path>?mode=ro`) so triage can never mutate the record being inspected.

| store | path | what it answers |
|---|---|---|
| **main** | `<data>/main.db` | Everything the application owns and reads back: evidence and its interpretation, **the read model every frontend draws from**, your unsent work, your preferences, terminal state, plan usage, uploads. Schema: `repository/impl/sqlite/schema.py`. |
| **audit** | `<data>/audit.db` | Debug-only records of what the *machinery* did and where it degraded: swallowed exceptions, detached processes, control-plane gestures, browser telemetry. It remains separate so it is readable when `main.db` is the suspect. `BAQYLAU_AUDIT=0` disables it (`audit/record.py`). |

**No application code outside `repository/impl/sqlite/` opens a database.** Read-only
operator triage with the `sqlite3` CLI is intentionally outside that architecture rule.
The one application module elsewhere
that does is `harness/impl/codex/canonical/title.py`, which is itself a repository
implementation and lives there only because a shared package may not contain a harness's
name. If you find SQL anywhere else, that is the bug.

CLI: `bin/baqylau-raw-events-audit session <session_id>` dumps every
`RawEventAudit` for a session; `... raw <raw_event_id>` does one. Each contains the exact
raw event and its optional `InterpretationAudit` with emitted canonical events. The CLI
prints JSON, base64-encodes payload bytes, and opens `main.db` read-only. Query the two
stores directly with `sqlite3 -readonly` for aggregate questions. The former
`bin/claude-audit.py` was deleted in the canonical rewrite and must not be used.

## The model (read this before querying)

Evidence flows one way, and each stage is recorded. **Only the daemon writes `main.db`.**
The daemon normally writes `audit.db` through injected `AuditRecorder`; `audit/record.py`
is the free-function floor for the few boot, guard, clipboard, and notification paths
without an injection graph. Audit writes are best effort and never raise.

```
hooks · statusline · otel receiver  ──POST exact bytes──▶  the daemon
   /api/harnesses/<name>/hooks      ──▶ hook gateway      ─┐
   /api/harnesses/<name>/telemetry  ──▶ telemetry gateway ─┤
                                                           ├──append──▶ raw_events
   INTERPRETER loop: pulled sources (transcripts, rollouts,┘
                     output chunks, liveness)
                       │
   translate ──▶ interpretations + canonical_events + interpretation_events
                 (ONE transaction: CanonicalEventRepository.record_translation)
                       │
                       │   ← the cursor is the seam between the two loops
                       ▼
   REACTION loop: page_from(reaction_progress.canonical_cursor)
                       │
       ├── 1. the WRITERS ──▶ session_data + session_data_actors + session_entries
       │                      (ONE transaction for the whole page:
       │                       SessionDataRepository.apply_page, which also
       │                       advances reaction_progress)
       └── 2. then side effects ──▶ sessions (upsert) · panes · interrupts ·
                                    plugin reactors · notifications
```

**TWO loops, and the split is the first thing to establish when something is
missing.** The interpreter translates evidence into facts and does nothing else
(its only side work is the two things translation itself needs: the sessions
upsert and shell-output following). Everything downstream of a fact — every side
effect and the whole read model — runs on the reaction loop, which follows the
canonical cursor independently. So "the feed is frozen" has two completely
different causes now, and `reaction_progress` tells them apart in one query.

- **`sessions` is NOT written at launch.** The row is born by the interpreter's
  session-upsert reaction from the session's own `session.started` FACT, and its two
  live columns (`terminal_window_id`, `harness_process_id`) are refreshed from the
  envelope of every later hook-borne fact — which is how a resume into a new window
  updates it. Nothing upstream of the store ever requires a row to exist: evidence
  may precede its session, and the first delivery is what births it.
- **`raw_events`** is *immutable evidence*: the exact bytes a source produced. Reusing a
  `raw_event_id` with a different payload raises `EventIdentityConflict` — that is
  corruption, not convergence. Re-recording an IDENTICAL observation is a deliberate
  no-op (sources re-read their last record on resume).
- **`canonical_events`** is an *idempotent projection*. `event_id` names a **fact**, so
  several independent sources may converge on one event; re-observing it is a no-op that
  only appends an `interpretation_events` row. The store keeps the **first writer** and does **not** compare
  bodies — a later, differing rendering is not lost, it stays recoverable from its own raw
  event.
- **`cursor`** (`INTEGER PRIMARY KEY AUTOINCREMENT`) is the monotonic ordering key
  everything pages by. `event_id` is *not* an ordering key.
- **There is no checkpoint table.** A pulled source resumes from the `source_position`
  of the LAST raw event carrying its `source_identity` — recorded progress and evidence
  are the same rows and cannot drift. "How far has this source been read?" is:
  `SELECT source_position FROM raw_events WHERE source_identity=? ORDER BY id DESC LIMIT 1`.
- **The untranslated backlog IS the queue**: the `pending_raw_events` table holds each raw
  event that has no verdict yet, in `raw_events.id` order. Every raw event leaves the backlog
  exactly once, because the verdict, the facts and the delete from `pending_raw_events` are
  written in one transaction.
- **A translation that disagrees with its evidence is a VERDICT, not a crash.** Five
  envelope checks (`engine/interpret/loop.py:checked`) compare each canonical event
  against the raw event it came from; a violation lands as `decision='translation_failed'`
  with the reason in `reason`, and the queue moves on.

**Who drives what.** One thread inside the dashboard server process, `baqylau-engine`
(`engine/worker.py`, `EngineWorker`), runs both loops as stages of one pass, with no
session-count cap. It has no timer tick. It sleeps in `WorkQueue.take()` (`core/work_queue.py`)
until a notice or a known deadline comes:

- `RAW`: a commit of raw events (the hook recorder thread, the puller, extension sources).
- `SOURCES`: a write to a watched input file or folder (FSEvents and kqueue,
  `core/input_events.py`, `core/kernel_events.py`), a new session, or the expiry
  deadline of the oldest output following.
- `PROCESSES`: the exit of a watched harness process (kqueue), so that liveness ends the
  session at once.
- `CANONICAL`: a commit of new facts.
- Deadlines: 1 s after a failed stage or source read (retry), 0.01 s after a bounded
  pass that did work (it continues until a pass finds no work), the extension source
  deadlines, and the journal retention (each hour).

One pass runs the ready stages in this order: extensions, processes, sources, extension
sources, raw, canonical, retention. A commit of facts puts a canonical notice. When an
earlier stage of the pass put it (for example the raw stage), the canonical stage runs in
the same pass. A pass that commits no fact runs no canonical stage (`engine/work_batch.py`,
`EngineWorkBatch._due`).

- The `Interpreter` (`engine/interpret/loop.py`) is the sources and raw stages. It expires
  stale output followings, pulls every unfinished session's sources, and translates the
  backlog (hook evidence included — hooks do NOT translate). The raw stage gets at least
  as much time as the other stages of the last pass (`RawShare`), so slow reactions
  cannot stop ingestion. A verdict with no facts waits for the next commit of the same
  pass (`extensions/interpretation_commits.py`); a proposal with facts commits before
  the next proposal.
- The `ReactionLoop` (`engine/react/loop.py`) is the canonical stage. It reads committed
  facts in COMMIT order across all sessions from `reaction_progress.canonical_cursor`,
  one page of at most 500 facts at a time. It folds each fact of the page through the
  writers in memory and commits the read model and the new cursor in one transaction
  for the page. Each row keeps the cursor of its own fact. Only after that commit do
  the side-effect reactions and the listeners run, fact by fact. A side effect that
  needs the session row (the tab renamer, an `AppliedSessionListener`) gets the row as
  its own fact left it, not the row at the end of the page, so each new title still
  renames the tab. A page that does not commit runs no side effect and
  does not move the cursor; the retry reads the same page again. It also owns `rebuild()`, which
  replays every fact into a cleared read model — writers only, no reactions, no
  listeners, so a rebuild never reopens a pane or fires a notification for something
  that happened last week.

A fact usually reaches the read model in the same pass as its raw event. A lag of one
pass is NOT a bug. An idle daemon makes no engine wakeups: if the engine thread does
nothing, look for a missing notice, not for a slow tick.

**Every other process is a thin HTTP client** — hooks, the status-line shim, the OTLP
receiver, the two panes, the keybinding and click handlers. None of them opens a
database, and none of them imports anything of ours. (The panes RENDER now, which is new;
what they still do not do is read a store.) (The status-line shim and the OTLP receiver used to write one directly; they
POST to the telemetry endpoint now, which is why a stopped daemon loses rate-limit and
metric captures rather than silently storing them.)

That leaves the key asymmetry behind the headline failure mode: hook and telemetry
deliveries are recorded by the **hook recorder thread** (`harness/hooks/recorder.py`, after the
reply) and the HTTP threads, not by the engine thread. So when the
engine thread stops but the daemon process lives, a session keeps accumulating raw
evidence and still looks partly alive, while NOTHING turns canonical. Only a fully dead
daemon stops capture too — and then each dropped delivery leaves a client-side `errors`
row (`func` = `<harness> hook (deliver)`, or `otel delivery (daemon unreachable)`).

## Schema

### `main.db` — 28 application tables

**The evidence spine** (what a session did):

| table | one row per | key columns |
|---|---|---|
| `raw_events` | one observation, verbatim | **`id`** (arrival order), `raw_event_id` (unique), `session_id`, `harness`, **`source_type`**, **`source_identity`** (the resume key), `source_name`, `source_position`, `actor_id`, `parent_actor_id`, `observed_at`, `encoding`, `payload` (BLOB), `terminal_window_id`, `harness_process_id`, `account_id`, `account_display_name` |
| `interpretations` | one translation verdict | `history_revision` + `raw_event_id` (PK, in this order: a lookup by `raw_event_id` alone SCANS the index, so always add `history_revision='default'`), `translator_version`, **`decision`** ∈ `translated` / `ignored_nonsemantic` / `ignored_unknown` / `translation_failed`, `reason`, `completed_at` — a raw row with NO verdict is the untranslated backlog |
| `canonical_events` | one interpreted fact | **`cursor`** (monotonic), `event_id` (unique), `schema_version`, **`event_type`**, `session_id`, `actor_id`, `turn_id`, `parent_actor_id`, `harness`, **`occurred_at`** (NULLABLE), `terminal_window_id`, `harness_process_id`, `accepted_at`, `payload` (JSON) |
| `interpretation_events` | one canonical event emitted by an interpretation | `event_id`, `raw_event_id`, `event_order`, **`storage_result`** ∈ `accepted` / `deduplicated` |
| `sessions` | one observed session — a READ-MODEL, born from `session.started` | `session_id`, `lead_actor_id`, `harness`, `harness_session_id`, **`source_reference`** (the transcript/rollout path), `working_directory`, `terminal_window_id`, `harness_process_id`, `created_at` |
| `shell_output` | one output file being followed | `session_id`, **`shell_id`**, `harness`, `actor_id`, `source_path`, `chunk_source_type`, `delete_source`, `initial_size`, `initial_modified_at`, `wait_for_source_change`, **`until`** ∈ `shell_finished` / `session_finished`, **`state`** ∈ `active` / `finishing`, `created_at` — removed once drained. (Was `operation_output`; the operation abstraction dissolved into per-kind events and only shells produce a followed file.) |
| `schema_version` | the store itself (singleton, `id=1`) | `version`, `applied_at` — a mismatch refuses to open the file |

**The read model** (what every frontend draws, and the ONLY thing they read). Written at
push time by the writers behind `SessionDataRepository`; nothing folds at read time.

| table | one row per | key columns |
|---|---|---|
| `session_data` | one session's own facts | `session_id` (PK), **`revision`**, `payload` (JSON `SessionFacts`) — title, state, working directory, account, goal, tasks |
| `session_data_actors` | one ACTOR's facts | `session_id` + `actor_id` (PK), **`revision`**, `payload` (JSON `ActorFacts`) — model, effort, status, usage, context, background work, statistics. A session with a lead and three subagents has four rows, because a model and a scoreboard are things an ACTOR has |
| `session_entries` | one immutable line of the feed | **`cursor`** (`INTEGER PRIMARY KEY AUTOINCREMENT`), `entry_id` (unique), `session_id`, **`entry_type`**, `actor_id`, `parent_actor_id`, `turn_id`, `occurred_at`, `summary`, `payload` (JSON body, the shape `entry_type` names) |
| `reaction_progress` | the reaction loop's high-water mark (singleton, `id=1`) | **`canonical_cursor`**, `updated_at` — how far the loop has folded `canonical_events` |

**One counter stamps both.** `session_data.revision`, `session_data_actors.revision` and
`session_entries.cursor` come from a single monotonic counter inside one transaction, so
"everything after cursor C" is ONE question with one answer across both kinds of change —
which is what lets an SSE frame carry an aggregate update and three entries with a single
id. A read's reported cursor is the MAX across the three tables, never the aggregate's own
revision (that routinely lags the newest entry).

**Content is embedded.** An entry's payload carries the text — a command and its output, a
file's diff, a message's prose — so there is no content route and no second request. The
`⧉copy` reference the old feed had is gone with it.

**Your unsent work** (state the session never sees; four tables, one composer):

`session_workspaces` (composer text/origin/sequence, queue origin, dialog attention id/origin)
· `composer_queue_items` (`session_id`, `position`, `text`)
· `dialog_answers` (`session_id`, `prompt_index`, `other_text`)
· `dialog_answer_selections` (`session_id`, `prompt_index`, `selection_index`, `selected_value`).

**What you chose** (nine tables that replaced one key–value blob store):
`notification_settings` (singleton `alerting_enabled`) · `session_notification_mutes`
· `session_view_modes` (CHECK-constrained to verbose/default/focus) · `hidden_directories`
· `new_session_preferences` (singleton) · `new_session_drafts` (per directory, with the
stale-write `sequence`) · `task_dismissals` (`session_id`, `task_id` — the id SET, so the
card returns when the list moves on) · `push_subscriptions` · `push_signing_keys`.

**The rest**: `pane_widths` · `opened_views` · `account_usage_snapshots` +
`account_usage_windows` (keyed by harness + account; `used_percent` is TEXT so a
`Decimal` never round-trips through a float) · `uploads` (the row beside each staged
attachment — the bytes stay on disk because the harness is handed an `@path`).

**Six opaque columns, and only six**: `canonical_events.payload` (a closed vocabulary the
codec validates on both encode and decode), `raw_events.payload` (the verbatim bytes,
which is the point), `state_files.content` in the audit database (free-form by contract —
recorded, never queried), and the three read-model payloads — `session_data.payload`,
`session_data_actors.payload`, `session_entries.payload` — which are closed typed
documents of `domain/sessiondata.py` and `domain/entries.py`, validated the same way the
canonical payload is and versioned by the same schema version. Everything else is a typed
column, and `test_no_key_value_table_exists` enforces it with exactly this list.

**`source_type` vocabulary** (which observer produced the evidence). Pushed to the daemon
over HTTP: `hook`, `teammate_hook`, `account`, `launch` (launch-time model/effort from the
hook's inherited environment), `output_location` (a hook's directive naming a command's
output file), and `otel` (the OTLP receiver's export, recorded by the telemetry gateway).
Pulled by the interpreter: `transcript`, `rollout`, `tasks`, `task_list`,
`foreground_output` (output chunks), `liveness` (the CLI process probe), and the
child/teammate variants `child_transcript`, `teammate_transcript`, `child_rollout`,
`child_replay`, `sidecar_rollout`, `sidecar_replay`.

**`event_type` vocabulary** (41, from `domain.events.EVENT_TYPES`):
`session.started` / `.finished` / `.title_changed` / `.account_changed` ·
`actor.started` / `.finished` / `.name_changed` / `.description_changed` /
`.assignment_started` / `.assignment_finished` ·
`turn.started` / `.finished` / `.aborted` · `message.created` · `reasoning.created` ·
`shell.started` / `.progressed` / `.input_provided` / `.finished` / `.output_located` /
`.backgrounded` / `.output_finished` · `file.accessed` · `search.performed` ·
`skill.started` / `.finished` · `web.fetched` · `worktree.changed` ·
`question.asked` / `.answered` · `plan.proposed` / `.resolved` ·
`compaction.started` / `.finished` · `usage.reported` · `context.reported` ·
`model.changed` · `effort.changed` · `goal.changed` · `task.changed` / `.list_changed`.

What CHANGED, because old notes and old rows in your head will not match:
- The seven `operation.*` events split by KIND. A shell keeps the whole lifecycle
  (`shell.*`); a file, a search, a fetch, a worktree move and a skill each report once, at
  result time, because nothing ever rendered their "start". So `search.performed` is one
  event, not a start and a finish.
- `attention.requested` / `.resolved` became `question.asked` / `.answered` and
  `plan.proposed` / `.resolved`. The never-emitted permission and confirmation kinds died
  with them, and a resolution carries no verdict word — what a person answered IS the
  answer.
- `actor.message_sent` merged into `message.created`, which gained a nullable
  `recipient_actor_id`. An actor-to-actor message is a message with a recipient, not a
  tool call.
- `session.working_directory_changed` is gone; a worktree move is `worktree.changed`.
- `task.changed` lost its `label` (always a copy of the id or the index) and
  `reasoning.created` lost its `summary` flag.

**`entry_type` vocabulary** (24, from `domain.entries.ENTRY_TYPES`) — the FEED's own
vocabulary, which is not the event vocabulary and does not try to be:
`turn_started` / `turn_finished` · `message` · `reasoning` ·
`shell_started` / `shell_output` / `shell_backgrounded` / `shell_finished` ·
`file` · `search` · `web` · `worktree` · `skill_started` / `skill_finished` ·
`question_asked` / `question_answered` · `plan_proposed` / `plan_resolved` ·
`compaction_started` / `compaction_finished` ·
`assignment_started` / `assignment_finished` · `model_change` / `effort_change`.

Facts that describe STATE rather than a moment — usage, context, the goal, the task list,
an actor starting — produce no entry at all: they change an aggregate row. So an event
with no matching entry is usually correct, and the way to check is which writer claims it
(`engine/sessiondata/`).

**`occurred_at` is NULL by design.** It means "when the *source* said this happened".
Sources carrying no clock of their own (hook payloads) honestly leave it unset; sources
that timestamp their records (transcripts) populate it. Every read path must fall back to
`accepted_at` (when *we* recorded it) — `ORDER BY MAX(COALESCE(occurred_at, accepted_at))`
is the sanctioned form, and a contract test
(`test_no_read_path_orders_on_a_bare_occurred_at`) forbids ordering on the bare column.
So **a mostly-NULL `occurred_at` is not a bug** and is not worth chasing.

### `audit.db` (`audit/record.py`, stored by `repository/impl/sqlite/audit.py`)

| table | one row per | key columns |
|---|---|---|
| `errors` | swallowed exception | `ts`, `session_id`, `script`, **`func`**, `traceback` (full), `context`, `pid` |
| `state_files` | notable non-error act | `ts`, `session_id`, `path`, **`action`**, `content`, `script`, `pid` |
| `spawns` | detached process launch | `ts`, `session_id`, `parent_script`, `child_pid`, `argv`, `purpose` |
| `streams` | detached tailer/watcher | `session_id`, `kind`, `agent_id`, `task_id`, `src_path`, `pid`, `started_at`, `ended_at`, `end_reason`, `lines_emitted` |

`state_files.action` values in use: **`control`** (every control gesture's OUTCOME —
`{control, request_id, status, reason, ms}`, written at the one dispatch point
`harness/services/controls.py HarnessControlService.execute`; `status` ∈ `acknowledged` /
`rejected` / `indeterminate` / `raised`, and `reason` carries the harness's own words,
e.g. a screen driver's failed step), `browser-event`, `browser-optimistic-action`,
`browser-client-failure` (the frontend telemetry channel — what the browser saw that the
server cannot), `web-reject` (a control POST bounced by the request guard, `content` names
the code and why), `web-push`, `notification-route`, `notification-suppressed`,
`telegram-notify`, **`pane-command`** (every pane keybinding gesture the daemon
executed — `{command, window_id, session_id, ok, why}`, written by
`terminal/panes/commands.py`; `path` is the keypress's working directory),
**`terminal-view`** (a mirror click-to-view toggle, `path` = the content
reference, `content` = `opened` / `closed`, written by
`terminal/services/views.py`).

`errors.func` values worth knowing: `interpreter (tick)` / `(source read)` /
`(source construction)` / `(resume positions)` / `(output expiry)` — the interpreter's
own contained failures, each naming the step; **`claude_code (agent sidecar refused)`**
— one subagent's meta file has a key that the model does not know, so only that
child is not read (see the empty assignment card shape); **`reactions (<step>)`** — the reaction
loop's, where `<step>` is `tick`, `session data` (a WRITER threw, so the read model did
not advance for that fact), `harness lookup`, or the class name of the failing reaction
or applied-actor listener; `<harness> hook (deliver)` — a hook that
could not reach the daemon; `otel delivery (daemon unreachable)` — a metrics export
with nowhere to go; `statusline capture` — a rate-limit report that never shipped;
**`small model (provider selection)`** — usage or executable selection failed;
**`small model (provider attempt)`** — one Codex or Claude attempt failed, including an
attempt for which the other provider later succeeded; **`small model (unavailable)`** —
all attempts failed or no provider was eligible; `automatic naming (initial)` and
`automatic naming (requested)` — the naming layer caught the final model or title error.
The context gives the provider, attempt number, failure stage, bounded provider output,
and provider availability where those fields apply.

`streams.kind` no longer has pane rows. They were written by the daemon's own pane render
loop, which is deleted — a pane is an independent client of `/sessionData` now and the
daemon keeps no record of one. What remains in this table is the output tailers.

**Only `control` and the `web-*`/notification rows carry the session in the `session_id`
COLUMN.** The `browser-*` telemetry rows leave it empty and bury it in the JSON, so a
`WHERE session_id='<sid>'` triage query returns nothing for them — match
`content LIKE '%<sid>%'` as well before concluding a gesture left no trace.

## Triage order

0. **Find out WHICH loop is behind.** One query, and it decides everything after it:
   ```sql
   SELECT (SELECT max(cursor) FROM canonical_events) AS translated,
          (SELECT canonical_cursor FROM reaction_progress) AS reacted,
          (SELECT max(cursor) FROM session_entries) AS newest_entry;
   ```
   `translated` far ahead of `reacted` means the REACTION loop is behind or dead: facts
   are arriving and nothing is folding them, so every frontend is frozen while the
   evidence keeps growing. `reacted` level with `translated` and the feed still stale
   means the interpreter stopped and there is nothing new to fold. A gap of a few is one
   tick and is normal.

1. **Establish the session EXISTS as a row, and which harness owns it.**
   `SELECT * FROM sessions WHERE session_id='<sid>'` — no row means no `session.started`
   fact has been translated for it yet. That is NOT a registration failure: the row is a
   read-model born by a reaction, so its absence means either the evidence has not been
   interpreted (check the backlog next) or no source ever produced a start fact.
   `harness` decides whose translator and control gestures apply; `source_reference` is
   the file the pulled sources read.
2. **Measure the untranslated backlog** — the fastest health check of the interpreter:
   ```sql
   SELECT count(*), min(raw_event_row_id), max(raw_event_row_id) FROM pending_raw_events;
   ```
   Do NOT join `raw_events` with `interpretations` for this: on the live store (10 GB)
   that join reads the whole index, and a full scan stopped the live interpreter for
   15 minutes. Run `EXPLAIN QUERY PLAN` first on any live query, and do not run a plan
   that SCANs `raw_events`, `interpretations`, `canonical_events`, `session_entries` or
   `interpretation_events`.
   No session filter, deliberately: there is no registration gate — facts legitimately
   precede their session, and one of them is what births it.
   A growing backlog with a stuck `min(id)` names the wedge (its `raw_event_id`); an
   empty backlog with a stale feed means recording stopped, not interpreting.
3. **Compare each pulled source's position against its file.** The position is the last
   recorded raw event: `SELECT source_position FROM raw_events WHERE source_identity=?
   ORDER BY id DESC LIMIT 1` against the real size of `source_reference`.
4. **Ask whether the interpreter is alive** — the `max(observed_at)` per `source_type`
   query below. Pulled types stale while `hook`/`otel` are current = the interpreter
   thread stopped, machine-wide.
   Then ask the same of the reaction loop: `reaction_progress.updated_at` is when it last
   committed anything. Stale while `canonical_events.cursor` climbs is the reaction
   thread dead, and its swallowed failures are `errors` rows with `func` LIKE
   `reactions (%)` — the parenthesis names which step: `tick`, `session data` (a writer
   threw), `harness lookup`, or the class name of the reaction or listener that failed.
5. **Read the translation verdicts** for the session: an `ignored_unknown` or
   `translation_failed` run explains a *specific* thing missing while everything else
   flows.
6. **`errors` around the symptom's timestamp** (`func` prefixed `interpreter (...)` for
   pull/translate/react swallows; `claude_code hook (deliver)` / `codex hook (deliver)`
   for a hook whose POST failed client-side; `hook delivery` for a delivery the daemon
   refused), then `state_files` for the gesture. `ts` is a REAL. Do not compare it with
   `strftime('%s', …)` alone: that is TEXT, SQLite puts each number before each text, and
   the filter finds no row. Write `ts > CAST(strftime('%s','now','-2 days') AS REAL)`.
7. **Exact bytes**: `bin/baqylau-raw-events-audit session <sid>` when you need to see what a
   source actually emitted rather than what we made of it.

## Known bug shapes → what to look for

### A session looks alive but its conversation stops (messages missing, feed frozen)

**The headline shape, and the first thing to rule out.** It now has TWO independent
causes, and step 0 of the triage order separates them before anything else:

- **The REACTION loop stopped.** `canonical_events` keeps growing, `reaction_progress`
  does not. Translation is fine, every fact is safely stored, and NOTHING is folded — so
  the feed, the list, the tab colours, the panes and the notifications all freeze
  together while the evidence and the verdicts keep flowing. This is the shape that did
  not exist before the split, and it is the one that looks least like a bug from the
  store: run the triage-step-0 query, and if `reacted` is stuck, read `errors` for
  `func LIKE 'reactions (%)'`. Nothing is lost — the loop resumes from its cursor and folds
  the backlog on the next tick, and `.venv/bin/python bin/baqylau-dashboard.py rebuild` replays
  the whole read model from the facts if a writer bug corrupted it.
- **The INTERPRETER stopped.** Nothing turns canonical while hook and telemetry
  deliveries keep landing on the HTTP threads — which is exactly why the session still
  looks partly alive. Both cursors sit still together.

One query names the second:

```sql
SELECT source_type, datetime(max(observed_at),'unixepoch','localtime')
FROM raw_events GROUP BY 1 ORDER BY 2 DESC;
```

If `hook`/`otel` are current but `transcript`/`rollout`/`foreground_output`
all stop at the **same instant**, the `Interpreter` thread stopped at that instant —
machine-wide, every session, not just this one. Distinguish the two sub-shapes with the
backlog query from the triage order:

- **backlog growing** → the thread is dead or a raw event has no verdict. The
  interpreter verdicts even translator BUGS (`translation_failed` with the exception
  name), so a persistent wedge should be impossible; if `min(id)` is stuck, read that
  raw event and the matching `errors` rows (`func` = `interpreter (translation)` /
  `interpreter (canonical consistency)`).
- **backlog empty, pulled types stale** → pulling stopped: look for `errors` rows with
  `func` = `interpreter (source read)` / `interpreter (source construction)` /
  `interpreter (tick)`, and check the position-vs-file-size comparison per source.
- **backlog empty, both cursors current, feed still stale** → not the daemon. The read
  model has the rows (check `session_entries` for the session directly), so the loss is
  between the route and the screen: a browser holding a stale cached SPA, or an SSE
  connection that dropped without reconnecting. `GET /sessionData/<sid>/entries` answers
  what the daemon would send.

Their *absence*, together with frozen pulled sources, means the thread died some other
way (or the server is running pre-fix code — it does **not** hot-reload; check
`bin/baqylau-dashboard.py status` and the process start time against the fix).

A restart is not a fix on its own: the source re-reads from its last recorded position
and, if the underlying record still fails, degrades again within seconds. Reproduce before and after:

```python
BAQYLAU_DATA_DIR=<a .backup copy>  # never the live store
from app import providers
from app.injection import registry, resolve
resolve(registry(), providers.interpreter).tick()
```

Take the copy with `sqlite3 "file:<main.db>?mode=ro" ".backup '<dest>'"` — a plain `cp`
of a WAL database yields `database disk image is malformed` and wastes a triage cycle.

### A working session shows as idle (green) for minutes, then catches up

The evidence is complete, and each fact arrives, but late. The usual lag from
`observed_at` to `interpretations.completed_at` is about 0.03 s. In this shape, it
is 2 to 130 s for each raw event of every session, and all
the sessions lag together. The lead actor keeps `awaiting_response` after
`turn.finished`, because a `UserPromptSubmit` hook gives no `turn.started` (its
`core_activity` step says `no activity events`). The next turn opens only when the
transcript record goes through the queue.

Measured, session c13b5736 (2026-11-27): another session ran `./gradlew test` from
10:42:41 to 10:45:45. Each commit took 1 to 30 s, and the backlog cleared at
10:45:48. The cause was the LaunchAgent: it had no `ProcessType`, so launchd ran the
daemon as `spawn type = daemon (3)`, at PRI 20, with CPU and I/O limits. Terminal
processes ran at PRI 31. A load of 8 `yes` processes for 45 s gave an average lag of
1.35 s. With `ProcessType` `Interactive`, the same load gave 0.21 s.

Find the shape with the lag for each 10 minutes:

```sql
SELECT strftime('%m-%d %H:%M', cast(r.observed_at/600 AS int)*600, 'unixepoch', 'localtime') b,
       count(*), sum(t.completed_at - r.observed_at > 5), round(max(t.completed_at - r.observed_at), 1)
FROM raw_events r CROSS JOIN interpretations t
  ON t.history_revision = 'default' AND t.raw_event_id = r.raw_event_id
WHERE r.id > (SELECT max(id) - 60000 FROM raw_events)
GROUP BY b HAVING sum(t.completed_at - r.observed_at > 5) > 0 ORDER BY b;
```

Then make sure that `launchctl print gui/$(id -u)/top.zhambyl.baqylau-dashboard`
shows `spawn type = interactive (4)`, and compare `ps -o pri` of the daemon with a
terminal process. See CLAUDE.md for the reload commands.

### A session never appears at all, though the harness is clearly running

A session appears exactly one way: a source produces evidence, the interpreter
translates it into a `session.started` fact, and the reaction to that fact writes the
row. So a lingering invisible session means one of the three stages did not happen —
the backlog is wedged (step 2 of triage), the translator refused the payload (look for
its `interpretations.decision` and `reason`), or the payload never carried a usable
source reference (a Codex hook pointing at a non-lead rollout). Find the waiting
evidence:

```sql
SELECT session_id, count(*), datetime(max(observed_at),'unixepoch','localtime')
FROM raw_events
WHERE session_id NOT IN (SELECT session_id FROM sessions)
GROUP BY 1 ORDER BY 3 DESC;
```

Rows here are recorded-but-invisible sessions: evidence exists, but nothing has yet
produced the `session.started` fact that births the row. Interpreting that fact makes
them appear on the next tick — nothing is ever lost. Note such a session has no pid: no
process-exit backstop, and no
deterministic pane anchor (panes anchor by focus only within seconds of start).

### A session ran hooks but no hook evidence was recorded at all

Hooks record NOTHING locally — each delivery is a POST to the daemon
(`client/claude_hook.py` or `client/codex_hook.py` → `/api/harnesses/<name>/hooks`), and a delivery the daemon
never accepted is lost by design (no fallback write). The loss is always audited;
read both sides:

```sql
SELECT datetime(ts,'unixepoch','localtime'), func, context
FROM errors WHERE func LIKE '%hook (deliver)%' OR func = 'hook delivery'
ORDER BY ts DESC LIMIT 20;
```

- **`<harness> hook (deliver)` rows** (client-side) — the POST failed: daemon down and
  `ensure_running` couldn't boot it within its timeout, daemon wedged past
  `DELIVERY_TIMEOUT_SECONDS`, or the daemon answered non-200. The `traceback` names
  which. A burst of these during a restart window is normal-ish (a few deliveries);
  a steady stream means the daemon can't start — check `bin/baqylau-dashboard.py status`
  and `dashboard%` errors.
- **`hook delivery` rows** (daemon-side) — the daemon refused it: an unparseable
  payload (400, gateway `ValueError`) or an `EventIdentityConflict` (409, same
  `hook_event_id` re-sent with different bytes). The context carries the harness and
  payload size; the client swallowed the same failure, so both rows describe one event.
- **Neither, and yet no `hook` raw events** — the harness never fired hooks at all
  (check `~/.claude/settings.json` wiring points at `client/claude_hook.py`; the
  installer `harness/impl/claude_code/install.py` writes it),
  or the hooks ran under an environment where the repo path is wrong.
- **No raw events for one Claude hook event only** — expected for each event
  outside `HookEvent` (`harness/impl/claude_code/hooks/constants.py`): those
  events give no fact, so the installer does not install them, and the gateway
  answers such a delivery and records nothing (for example `PostToolBatch`,
  `MessageDisplay`, `Notification`, `TeammateIdle`). Older rows of these events
  stay in the store.

### The dashboard is unreachable, or needed several refreshes to load

Check the operational audit first — this is machinery, not session data:

```sql
SELECT datetime(ts,'unixepoch','localtime'), func, substr(traceback,-400)
FROM errors WHERE func LIKE 'dashboard%' ORDER BY ts DESC LIMIT 10;
```

- **`… was written by schema version N`** — `main.db` was written by other code
  while this process expects `domain.codec.SCHEMA_VERSION`, or vice versa. The server
  crash-loops. The companion signature is a long run of **`dashboard serve (lock denied)`**
  rows every ~10s (the supervisor retrying against a port/lock the dying process holds) and
  **`CanonicalCodecError: unsupported canonical schema version: N`** from any read path
  decoding older rows. Fix by getting code and store to the same version and restarting
  once; the retry rows stop the moment one server holds the lock.
- Confirm what the store actually says. **Two different version numbers, do not confuse
  them**: `SELECT * FROM schema_version;` is the FILE's table layout
  (`repository/impl/sqlite/schema.py`, refused by `SchemaVersionMismatch` at open), while
  `.venv/bin/python -c "from domain.codec import SCHEMA_VERSION; print(SCHEMA_VERSION)"` is the
  canonical PAYLOAD schema, refused per row by `CanonicalCodecError` on decode.

### One specific thing never appears, but everything else flows

Two candidates now, and they are one query apart. Either the TRANSLATOR never made the
fact, or a WRITER never turned the fact into a row. Ask the log first:

```sql
SELECT event_type, count(*) FROM canonical_events
WHERE session_id='<sid>' GROUP BY 1 ORDER BY 2 DESC;
```

- **The fact is not there** → the translator. Read the verdicts below.
- **The fact IS there and the feed lacks it** → the writer. Check whether the entry
  exists (`SELECT entry_type, count(*) FROM session_entries WHERE session_id='<sid>'
  GROUP BY 1`), remembering that state-shaped facts produce no entry by design (see the
  `entry_type` list). If the entry is genuinely missing, the mapping in
  `engine/sessiondata/entries.py` is where it is decided, and
  `.venv/bin/python bin/baqylau-dashboard.py rebuild` (daemon stopped) re-derives the whole read
  model from the facts once the writer is fixed — no evidence is re-read and nothing is
  lost.

The translator's verdicts:

```sql
SELECT t.decision, t.reason, count(*)
FROM raw_events r
CROSS JOIN interpretations t ON t.history_revision='default' AND t.raw_event_id=r.raw_event_id
WHERE r.session_id='<sid>' GROUP BY 1,2 ORDER BY 3 DESC;
-- CROSS JOIN keeps raw_events (found by session_id) as the outer loop. With a
-- plain JOIN, SQLite reads every interpretation of the default history first.
```

- **`ignored_nonsemantic`** — plumbing the translator deliberately drops. Expected in bulk.
- **`ignored_unknown`** — a record shape this translator has no rule for. Expected in bulk
  too (harnesses emit plenty we do not model); only interesting when the *missing thing*
  matches it.
- **`translation_failed`** with a `reason` — the actionable one. Real examples:
  `unmapped Codex tool: write_stdin`, `Codex write_stdin references unknown process
  session: <id>`. A tool absent from the dashboard whose reason says "unmapped" is a
  translator gap, not an ingest failure — the evidence is safely in `raw_events` and will
  translate once the rule exists.
- **`translation_failed`** with the reason `See the recorded processing steps`, in bulk
  from one harness version on: usually a key that a strict record model refuses
  (`extra_forbidden`), or a value that a closed type refuses (`literal_error`). The
  messages of these records do not show on the dashboard. Parse the failed payloads
  (zlib when `payload_codec='zlib'`) with `transcript_parser.parse_line` to see the
  refused key and its value.
- **`translated`** with the reason `See the recorded processing steps` can hide a failed
  step. When one step gives facts (for example the session start facts of the lifecycle
  step), the verdict is `translated`, also when the activity step failed and its facts
  are lost. `bin/baqylau-raw-events-audit raw <raw_event_id>` shows each step with its
  `reason`. This query finds the failed steps of one session, failed verdicts included:

  ```sql
  SELECT r.id, json_extract(step.value, '$.stage') AS stage,
         json_extract(step.value, '$.reason') AS reason
  FROM raw_events r CROSS JOIN interpretation_journals j
    ON j.history_revision = 'default' AND j.raw_event_id = r.raw_event_id,
    json_each(j.proposal, '$.stored_steps') AS step
  WHERE r.session_id = '<sid>' AND json_extract(step.value, '$.decision') = 'translation_failed';
  ```

**Claude Code tasks that vanish 5 s after the last one is completed are not lost.**
Claude Code's own task view hides a list when every task in it is completed, and 5 s
later (`resetTaskList`) it deletes each `tasks/session-<id prefix>/<n>.json`. The
`task_list` source then reads an empty list, and the read model mirrors it. The
`task.changed` facts stay in `canonical_events`.

### The model/effort selectors sit empty (or on the wrong value) for a fresh session

Launch-time selections have exactly one evidence source: the launcher exports
`BAQYLAU_LAUNCH_MODEL`/`BAQYLAU_LAUNCH_EFFORT` on the launched CLI, the hook
entry ships them as launch headers, and the gateway records ONE `launch` raw
event per SessionStart — translated to `model.changed`/`effort.changed` with
`reason="selected"` (measured, session 7245e266: before this event existed, a
dashboard launch showed no model for the first three minutes and no effort
ever — Claude Code never echoes the effort, and reports the model only on the
first assistant record). Triage: is the `launch` raw event there (`source_type
= 'launch'`)? If not, the launch bypassed the dashboard launcher (a hand-typed
`claude` carries no env), the running daemon predates the feature, or the
SessionStart delivery itself was lost (see the hook-evidence shape). If it
exists, read its translation verdict. Interleaved wrong-model values are NOT a
shape any more, and this is worth knowing: a model belongs to an ACTOR, so a
subagent's model lands on the subagent's row in `session_data_actors` and cannot
overwrite the lead's. Read the two rows and see which one is wrong:
`SELECT actor_id, payload FROM session_data_actors WHERE session_id='<sid>'`.

### A subagent finished but its answer is missing (an empty assignment card)

The assignment entry says `succeeded` and its `result` is empty, so the feed shows
a finished agent that reported nothing. Observed once in eight live runs; the
mechanism is known and the diagnosis is one query.

**There is exactly ONE source for that text**, which is the first thing to know.
The Agent tool's own `PostToolUse` hook carries `isAsync: true` /
`status: "async_launched"` — the tool call returns the moment the agent is
launched — so it is correctly ruled `ignored_nonsemantic` and produces no finish
fact at all. The finish comes only from the parent transcript's
`<task-notification>`, and the answer only from the `<result>` tag inside it.

**And that channel may fire more than once for one agent**, which the harness
says itself, inside the block: "A task-notification fires each time this agent
stops with no live background children of its own. The user can send it another
message and resume it, so the same task-id may notify more than once." Canonical
identity is derived from the tool-use-id, so every notification for one agent
collapses onto ONE event — and the store keeps the FIRST WRITER without comparing
bodies. A first stop that carried no result text therefore decides the rendering
permanently, and a later notification that did carry text is deduplicated away.

**First, rule out a refused sidecar.** If the child shows no activity at all,
look for `errors.func = 'claude_code (agent sidecar refused)'` with the session
id. The strict `AgentMetaFile` model refuses a key that it does not know. The
refusal stops only that child: its transcript stays unread, and its read
position does not move. When the model knows the key and the daemon restarts,
the rebuilt source reads the child from the start, so no reprocess is necessary.

Which of the two it was, in one query:

```sql
SELECT ie.raw_event_id, ie.storage_result, r.source_type
FROM interpretation_events ie JOIN raw_events r USING(raw_event_id)
WHERE ie.event_id = '<the assignment event_id>';
```

- **Two or more rows** → the collapse. A later observation carried the answer and
  was discarded as a duplicate. Read the deduplicated raw event
  (`bin/baqylau-raw-events-audit raw <id>`) to see the text that was lost;
  nothing is gone from the evidence, only from the projection.
- **One row** → the harness genuinely omitted `<result>` on the stop it reported.
  Confirm by reading that raw event's notification block: if there is no
  `<result>` tag, the answer was never sent and no amount of our machinery would
  have had it.

**The answer usually exists elsewhere either way**, which is what makes a backfill
thinkable if this ever stops being rare: the child announces its own final message
in its OWN transcript, so it is already stored as an `end_turn` message entry on
the child actor, and the notification names an `<output-file>` holding the agent's
output. Both were present in every run measured. No backfill is implemented, and
deliberately so — one occurrence in eight is not enough to justify a second source
of truth for the same field, and a wrong backfill would show an answer the parent
never received.

### An event's content looks wrong / two sources disagree

Convergence is by design: several sources may describe one fact. Read the fan-in:

```sql
SELECT event_id, count(DISTINCT raw_event_id) n
FROM interpretation_events GROUP BY 1 HAVING n > 1 ORDER BY n DESC LIMIT 10;
```

Multi-raw events are **normal** (measured: ~200 events with 2–4 sources, one with 32).
`storage_result` says which observation was `accepted` (the first writer, authoritative)
and which were `deduplicated`. **The first writer wins, and bodies are not compared** — so
if the stored rendering is the poorer one, the fix belongs in the *ordering or the identity
derivation*, not in the store. To see what the losing observer said, pull its raw event:
`bin/baqylau-raw-events-audit raw <raw_event_id>` — nothing is lost.

An `EventIdentityConflict` naming a **raw** event (`raw event identity reused`) is
different and is a genuine corruption signal: the same evidence id arrived with different
bytes.

### A status or an actor state is wrong after facts from two sources

Hooks come over HTTP at once. A transcript is read when its file notice reaches the one
engine worker: about 0.4 s later alone, and 1–5 s later on a loaded machine (measured in
the live e2e, 2026-10-21). So a later hook fact can have a LOWER cursor than an earlier
transcript fact, and the read model must give the same result in both orders. Two shapes
were found this way, and both are fixed:

- **A fast subagent shows as running after it finished.** SubagentStop came before the
  first read of the child transcript, and the transcript's `actor.started` reopened the
  child. Now the child start has the time of its first record, and a start that happened
  before a child's finish does not reopen it (`actor_end.started_before_finish`).
- **A waiting question shows as `thinking`.** The PreToolUse hook gave `question.asked`
  before the transcript gave `turn.started`. Now an actor with a waiting dialog always
  shows `awaiting_attention` (`actor_status_attention._shown_waiting`).

To find a new one, list the facts of the actor with their source and time, and look for
a fact whose source time (`occurred_at`) is older than a fact with a lower cursor:

```sql
SELECT c.cursor, c.event_type, r.source_type, r.source_name,
       c.occurred_at, c.accepted_at, r.observed_at
FROM canonical_events c
JOIN interpretation_events ie ON ie.event_id = c.event_id AND ie.storage_result = 'accepted'
JOIN raw_events r ON r.raw_event_id = ie.raw_event_id
WHERE c.session_id = ? ORDER BY c.cursor;
```

Run this on an e2e store or on a copy of the live store: `interpretation_events` has no
index on `event_id`, so the join scans that big table.

### A control gesture (send / interrupt / rename / answer) did nothing

The server-side trace is `state_files`; the browser-side trace is the same table's
telemetry actions, and you usually need both:

```sql
SELECT datetime(ts,'unixepoch','localtime'), action, substr(content,1,400)
FROM state_files
WHERE session_id='<sid>' OR content LIKE '%<sid>%' ORDER BY ts;
```

- A **`control`** row is the gesture's own verdict and is where to start.
  **`status: "indeterminate"` is a FAILURE**, and the one most easily missed: the request
  arrived and the gesture was attempted, but the harness never confirmed it — a screen
  driver that bailed, a paste the TUI refused. `reason` names the step. It is served as
  **HTTP 202**, which every `r.ok` check calls success, so the browser's own row for the
  same gesture reads `command.ok`. Trust the `control` row, not the browser's.
  `status: "raised"` means the gesture threw; the traceback is in `errors`.
  A short `ms` against a screen driver is itself diagnostic — a driver that bailed in
  under its step timeout did not wait for anything, it failed on a screen it had already
  read (measured, codex session 01a0037d: 440ms against a 2.5s `STEP_TIMEOUT_S`, because
  codex-cli 0.147.0 had dropped the picker step the driver was looking for).
- A **`web-reject`** row means the request arrived and the guard bounced it — `content`
  carries the code and reason (missing header, foreign origin, read-only).
- A **`browser-client-failure`** row is the browser reporting a request that failed on its
  side; paired with no server row at all, the request never arrived (tunnel/upstream drop).
- **No row of any kind** means the gesture never left the page — look at
  `browser-event` rows for the load and any JS error, and remember a stale cached SPA is a
  standing cause (the server restart bumps its build id but cannot evict the browser's
  cache; the user must hard-reload).

A `send_text` row with `status: "indeterminate"` and reason `terminal message was
not delivered` means delivery was VERIFIED against the input box and the message
never left the draft (the post-paste Enter is swallowed intermittently; the
handler retries it, then reports honestly). An older `acknowledged` row with the
message still sitting in the box predates that verification.

Note the tunnel is a distinct failure domain from the bind: reproduce against
`http://127.0.0.1:8377` before blaming the application. A request that is 200 locally and
4xx/3xx through `https://baqylau.zhambyl.top` is a proxy concern, not an app bug.

### A kitty pane is frozen, blank, or stuck on its startup banner

**The panes render themselves now.** `client/terminal_pane.py` fetches
`GET /sessionData/<sid>`, one entries page at that cursor, then follows
`/sessionData/<sid>/stream`, and paints the ANSI itself (`client/_model.py` folds,
`client/_render.py` draws). The daemon renders nothing for a pane and holds no per-pane
state: no shared block model, no lock, no keep-warm timer. Two consequences for triage:

- **There are no `streams` rows for panes any more.** The old `pane-mirror` /
  `pane-scoreboard` rows came from the daemon's own render loop, which is deleted. Their
  absence is not evidence of anything; do not go looking for them.
- **A resize is a repaint, not a reconnect.** The pane redraws from the model it already
  holds on SIGWINCH, and no width crosses the socket. A pane that is wrongly wrapped
  after a resize is a client bug, not a stream problem.

So a broken pane is one of three shapes:

- **The daemon is down or restarting.** The pane retries every couple of seconds and
  recovers on its own the moment `serve()` is back. Check
  `bin/baqylau-dashboard.py status`. This is the designed single point of failure, not a
  pane bug.
- **The pane has nothing to draw.** Ask the daemon what it would send:
  `curl -s localhost:8377/sessionData/<sid>/entries | head -c 400`. Empty or stale means
  the read model is behind — the reaction-loop shape above — and the pane is an honest
  window onto that. Check triage step 0 before suspecting the pane.
- **The pane is drawing the wrong thing.** The fold and the paint are the client's, so
  this is the one shape that is genuinely the pane's own: run it by hand and watch.
  `.venv/bin/python client/terminal_pane.py 127.0.0.1 8377 <sid>` prints the mirror to your terminal,
  and `tests/test_canonical_clients.py::test_the_pane_folds_a_command_and_paints_it_at_its_own_width`
  is the check to extend if a command folds wrong.

One process paints both panes of a session. The scoreboard window runs
`client/terminal_scoreboard.py <sid>`. That small program sends its terminal to the mirror
process of the session on a Unix socket (`baqylau-pane-<uid>-<sid>.sock` in the temporary
directory), and the mirror process paints the scoreboard there. Only the mirror that holds
the session lock listens, so a mirror that you run by hand does not take the scoreboard. A
scoreboard window that closes about 10 s after it opens did not find a mirror process that
listens: the mirror process is gone, or it is an old process from before this change.

A pane that never opens at all is a different question and still the daemon's: panes are
opened by `PaneCanonicalEventReaction` on the reaction loop, so a session with no
`sessions` row, or a row with a NULL `terminal_window_id`, gets none. `SELECT session_id,
terminal_window_id, harness_process_id FROM sessions WHERE session_id='<sid>'` — a NULL
window is a headless launch, which correctly gets no panes.

### A new session finished at once as `terminal_reassigned`, or its tab shows no colour

Both come from the time between the engine and the pane thread. The pane thread
(`terminal/panes/reaction_thread.py`) writes the `baqylau_session` tag of a window after
the engine has seen the session start, and a busy machine makes that gap longer.

- **`session.finished` with `reason: terminal_reassigned` less than a second after
  `session.started`, after `/new` or `/clear`.** The old session ended first (its
  `session.finished` has `reason: clear`), and two new window reads still showed its tag.
  A tag of a session that does not run now gives the window to no session
  (`engine/interpret/liveness.py` `_keeps_window`); only a running session can take a
  window. Check the order: `SELECT cursor, session_id, event_type, json_extract(payload,
  '$.reason') FROM canonical_events WHERE terminal_window_id='<window>' ORDER BY cursor`.
- **The tab of a resumed session keeps no colour, but the session is live.** The last
  status change came before the tag, so its paint found no window. The painter
  (`terminal/tabs.py`) keeps the colour that the tab must show, and the pane thread paints
  it after it tags the window (`window_tagged`).

### Usage / cost numbers look wrong

`usage.reported` and `context.reported` events carry them, and `otel` is a pushed source —
so these survive a dead scheduler and can look healthy while the conversation is frozen.
Sum from the events rather than trusting any rendered total, and check `harness`: a
harness whose model has no price entry reports tokens without cost by design, which reads
as "$0.00" rather than as a missing number.

## Output contract

Report: (1) the bug in one sentence, (2) the evidence rows (timestamps + table), (3) the
code path responsible (file + mechanism), (4) a suggested fix. If the evidence is
inconclusive, say exactly which signal is missing and what extra instrumentation would
capture it next time.

Two habits that paid off and are cheap to repeat: **compare a source's last recorded
position against its file** before theorising, and **reproduce against a `.backup` copy**
so you can prove the failure and then prove the fix.
