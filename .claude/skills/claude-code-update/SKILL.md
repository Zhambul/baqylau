---
name: claude-code-update
description: Make baqylau ready for a new Claude Code version. Run the Claude Code e2e with the new version, add the record keys that baqylau cannot read, then commit, deploy, and process the failed records again. The automation "claude-code-update" starts it with the previous and the new version, for example `/claude-code-update 2.1.318 2.1.319`.
argument-hint: "<previous version> <new version>"
---

# claude-code-update — make baqylau ready for a new Claude Code version

Claude Code updates itself about one time each day. A new version can add keys
to its records. baqylau reads the records with strict models (`extra="forbid"`),
so a record with a new key fails (`translation_failed`), and its message does not
show on the dashboard. A new version can also change what a record holds, or
when its hooks and its transcript records come. Such a change gives no failed
record, but wrong facts: a turn in the wrong state, a fact in the wrong turn, or
an old text. This skill finds both with the live e2e, before the real sessions
of the user show the problem.

The arguments are the previous version and the new version: `$ARGUMENTS`.

## 1. Start

1. Follow section 1 of the `automation-release` skill.
2. Make sure that `~/.local/bin/claude --version` shows the new version.

## 2. Run the Claude Code e2e

```sh
kitten @ ls > /dev/null
for run in 1 2 3; do
  BAQYLAU_E2E_REAL_TERMINAL=1 BAQYLAU_E2E_BROWSER=1 .venv/bin/python -m pytest \
    tests/e2e/test_scenarios.py tests/e2e/test_chrome_permission.py tests/e2e/real_terminal tests/e2e/browser \
    -q -n 8 --dist load --maxschedchunk 1 -k "not opencode and not codex" \
    --e2e-data-dir /tmp/claude-code-update-<new version>-$run
done
```

- It runs each live test that a Claude Code version can change, with real
  sessions in isolated homes: the scenarios, the Chrome permission, the real
  terminal journeys and the browser checks (142 tests on 2026-11-23). Do not
  use `-x`: one failure must not stop the run before the other failures show.
- Run 1 uses the real model, because a new version has no stored model replies.
  Runs 2 and 3 use the stored replies, so they are fast and spend few tokens. A
  stored reply comes at once, so the hooks and the transcript records come close
  together, and a race between them shows. On 2026-11-23, three such races
  failed in 25 % to 50 % of the runs, and each passed when it ran alone.
- Each failure writes `e2e-failure-report.txt` into the folder of its worker,
  `/tmp/claude-code-update-<new version>-<run>/<run id>/gw<n>/`, beside the
  `main.db` and the `audit.db` of that worker.

The e2e shows only the records that its own sessions write. Some records come
only from the sessions of the user: on 2026-11-24, a compaction key of 2.1.327
was in 10 of 65 live compaction records and in no e2e record. A failure can
also hide in a step under a `translated` verdict, when another step of the
record gave facts. So also find the live records with a failed step since the
previous version came. A failed step that the current code reads is an old
failure, for example of a session that still runs and was not processed again.
The script parses each failed payload with the current code, and tells which
ones it reads:

```sh
.venv/bin/python - "$(stat -f %m ~/.local/share/claude/versions/<previous version>)" <<'PY'
import os, sqlite3, sys, zlib
from harness.impl.claude_code.canonical.transcript_parser import parse_line
db = sqlite3.connect(f"file:{os.path.expanduser('~/.local/share/baqylau/main.db')}?mode=ro", uri=True)
for raw_id, session_id, source_type, codec, payload in db.execute("""
    SELECT DISTINCT r.id, r.session_id, r.source_type, r.payload_codec, r.payload FROM sessions s
    CROSS JOIN raw_events r ON r.session_id = s.session_id AND r.observed_at > ?
    CROSS JOIN interpretation_journals j
      ON j.history_revision = 'default' AND j.raw_event_id = r.raw_event_id,
    json_each(j.proposal, '$.stored_steps') AS step
    WHERE json_extract(step.value, '$.decision') = 'translation_failed'""", (sys.argv[1],)):
    line = (zlib.decompress(payload) if codec == "zlib" else payload).decode()
    try:
        parse_line(line)
        verdict = "old: the current code reads it"
    except Exception as error:  # noqa: BLE001
        verdict = f"new: {error}"
    print(session_id, raw_id, source_type, verdict)
PY
```

- **old**: write its session for section 6, and do not sort it as a failure.
- **new**: sort it in section 3, as you sort a failure of the e2e. A record
  that is not a transcript record (for example a hook) is always "new": read
  its step reason with the `audit-debug` skill.

If all tests pass in the three runs and the script shows no "new" record,
there is nothing to change. Do not commit and do not deploy. End the run with
"Claude Code <new version>: the e2e passed, no change needed".

## 3. Sort each failure

Find the cause of each failure in its evidence before you sort it. The name of
the test, and a pass when it runs alone, do not tell the cause. Read the failure
report, then the store of its worker with the `audit-debug` skill: the facts of
the session, the order and the content of its hook and transcript raw events,
and the control rows in `audit.db`.

- **A record that baqylau cannot read** (`has decision 'translation_failed'`, or
  a failed live step with `extra_forbidden` or `literal_error`): go to section 4.
- **A wrong fact or a wrong state with no failed record** (a turn in the wrong
  state, a fact in the wrong turn, an old text, a control that did not complete):
  compare the raw events with what the code expects. When the new version writes
  other content in a record, or its hooks and transcript records come in another
  order, it is a version problem. Repair it with a test that fails before the
  repair, and replay the store of the failure with the repair. If the cause is
  not clear, or the repair changes a design, end the run and describe the cause
  and the evidence.
- **An account problem** ("Login expired", a usage limit or an expired key, on
  the screen or in a message): this is not a code problem. Write it in the
  result, and run the tests again when the account works.
- **A session that did not start**, or a terminal screen that changed: read the
  diagnostics of the failure (the launch window, its process and its screen).
  Repair it only when the cause is clear and the repair is small. If not, end the
  run and describe the cause.
- **A model answer that is different**, and the screen shows that the model did
  not do what the scenario asked: this is not a version problem. Run the scenario
  again one time. If it fails again, write it in the result. Do not change code
  for it.

## 4. Add a new key

The earlier repairs are examples: `git show e399b3e9` (2.1.318 and 2.1.317),
`git show 83b50b2c` (2.1.309) and `git show b073d596` (2.1.307).

1. Find the model of the record in `harness/impl/claude_code/canonical/record_*.py`.
   The `audit-debug` skill tells how to read a raw record.
2. Add the key as an optional field with its alias, for example:

   ```python
   prompt_cache_requested: Annotated[str | None, Field(alias="promptCacheRequested")] = None
   ```

   Use the most specific type that the payload shows. Write the version in the
   docstring of the model.
3. If the key changes what the user sees (for example a new kind of message), do
   not guess. End the run and describe the key and the payload.
4. Add a test that reads a record with the key, like
   `tests/test_claude_effort_and_cache_keys.py`.
5. If vulture reports the new field as not used, add it to `vulture_allowlist.py`.
   This file has WIP: stage only your lines (`automation-release` section 3).
6. Run the failed scenarios again: add `--lf` to the e2e command.

## 5. Commit and deploy

Follow sections 3 and 4 of `automation-release`. Write a commit title like
"Support the Claude Code <new version> <what changed>".

## 6. Process the failed records again

Do this only after a deploy. The real sessions that used the new version before
the repair can have failed records.

1. Get the time of the update, in Unix seconds:

   ```sh
   stat -f %m ~/.local/share/claude/versions/<new version>
   ```

2. Find the sessions with a failed step after that time. The query also finds
   the records with a `translation_failed` verdict:

   ```sh
   sqlite3 -readonly ~/.local/share/baqylau/main.db "
     SELECT DISTINCT r.session_id FROM sessions s
     CROSS JOIN raw_events r ON r.session_id = s.session_id AND r.observed_at > <update time>
     CROSS JOIN interpretation_journals j
       ON j.history_revision = 'default' AND j.raw_event_id = r.raw_event_id,
     json_each(j.proposal, '\$.stored_steps') AS step
     WHERE json_extract(step.value, '\$.decision') = 'translation_failed'"
   ```

3. For each session:

   ```sh
   curl -s -X POST -H 'Content-Type: application/json' \
     http://127.0.0.1:8377/api/history/sessions/<session_id>/reprocess
   ```

   - The answer gives a `history_revision`. A 409 answer tells that the session
     is not finished. Write that session in the result, and continue.
   - Any other error answer (for example "extension management is read-only"):
     stop this section. Write the answer and the sessions in the result.
   - Read `GET http://127.0.0.1:8377/api/history/candidates/<history_revision>`
     until its `state` is `ready` or `failed`.
   - When it is `ready`, activate it:

     ```sh
     curl -s -X POST -H 'Content-Type: application/json' \
       http://127.0.0.1:8377/api/history/candidates/<history_revision>/activate
     ```

## 7. End the run

Follow section 5 of `automation-release`. In the result, also write the new keys
and the sessions that you processed again or could not process.
