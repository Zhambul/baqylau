---
name: claude-code-update
description: Make baqylau ready for a new Claude Code version. Run the Claude Code e2e with the new version, add the record keys that baqylau cannot read, then commit, deploy, and process the failed records again. The automation "claude-code-update" starts it with the previous and the new version, for example `/claude-code-update 2.1.318 2.1.319`.
argument-hint: "<previous version> <new version>"
---

# claude-code-update — make baqylau ready for a new Claude Code version

Claude Code updates itself about one time each day. A new version can add keys
to its records. baqylau reads the records with strict models (`extra="forbid"`),
so a record with a new key fails (`translation_failed`), and its message does not
show on the dashboard. This skill finds the new keys with the live e2e, before
the real sessions of the user show the problem.

The arguments are the previous version and the new version: `$ARGUMENTS`.

## 1. Start

1. Follow section 1 of the `automation-release` skill.
2. Make sure that `~/.local/bin/claude --version` shows the new version.

## 2. Run the Claude Code e2e

```sh
.venv/bin/python -m pytest tests/e2e/test_scenarios.py -q -n 6 --dist load --maxschedchunk 1 \
  -k claude_code --e2e-data-dir /tmp/claude-code-update-<new version>
```

- It runs the 94 Claude Code scenarios with real sessions in isolated homes. A
  new version has no stored model replies, so this first run uses the real model.
- The e2e fails a scenario when baqylau cannot translate a record. The failure
  shows the raw record, its decision and the reason.

If all scenarios pass, there is nothing to change. Do not commit and do not
deploy. End the run with "Claude Code <new version>: the e2e passed, no change
needed".

## 3. Sort each failure

- **A record that baqylau cannot read** (`has decision 'translation_failed'`): go
  to section 4.
- **A session that did not start**, or a terminal screen that changed: read the
  diagnostics of the failure (the launch window, its process and its screen).
  Repair it only when the cause is clear and the repair is small. If not, end the
  run and describe the cause.
- **A model answer that is different** (the model did not do what the scenario
  asked): this is not a version problem. Run the scenario again one time. If it
  fails again, write it in the result. Do not change code for it.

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

2. Find the sessions with failed records after that time:

   ```sh
   sqlite3 -readonly ~/.local/share/baqylau/main.db "
     SELECT DISTINCT r.session_id FROM interpretations i
     JOIN raw_events r ON r.raw_event_id = i.raw_event_id
     WHERE i.history_revision = 'default' AND i.decision = 'translation_failed'
       AND i.completed_at > <update time>"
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
