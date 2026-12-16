# Grok Build

Baqylau uses the installed Grok CLI and its current account. The dashboard
and the Kitty pane show the same session events. We tested Grok Build 2.0.21.

## Setup

Sign in to Grok. Run these commands from the baqylau checkout.

```sh
grok models
.venv/bin/python -m harness.impl.grok.install
```

The installer writes `hooks/baqylau.json` in `$GROK_HOME`. The default directory
is `~/.grok`. If you have no status line, the installer adds a command to
`[ui.status_line]` in `config.toml`. This command supplies the context count.
If you have a custom status line, the installer keeps it. In this case,
baqylau does not get the context count from Grok.

Restart the dashboard after a plugin update. On this Mac, use the LaunchAgent.

```sh
make build-frontend
launchctl kickstart -k gui/$(id -u)/top.zhambyl.baqylau-dashboard
bin/baqylau-dashboard status --port 8377
```

Start a new Grok process or resume a session. Review the Grok trust dialog
for each new directory. Grok runs hooks only in trusted directories.
To use a different dashboard, set `BAQYLAU_DASHBOARD_PORT` before you start Grok.

Select **Grok** in the dashboard. The model menu uses the local model cache.
**Grok CLI default** lets the CLI select the model. Select a model to see
its available effort settings.

## Session controls

- Start, resume, rename and close sessions. Send text, files and images.
  Queue a prompt during a turn. Interrupt active work or send it to the background.
- Change the model or effort. Compact the context. Rewind the conversation.
  A conversation rewind does not restore files.
- Answer questions and review shell command requests. Approve a plan,
  dismiss it or request changes.
- Use an empty input field for a rename or a change to the session settings.
  Baqylau rejects these commands if they can overwrite a draft.

## Session data

Baqylau reads Grok hooks and local state files. It records prompts, replies,
subagent assignments, shell results, file operations, skills, web requests,
tasks, plans, compaction and turn outcomes. It follows background command
output in the Grok project directory. It reads token counts and any cost
that Grok reports. The plan meter uses `grok usage --json` for the plan name and total.
For a Cursor login, Baqylau uses the session in the selected Grok home to
read the two model limits from `api2.cursor.sh`. If this request fails,
the meter shows the total only.

Grok controls account selection. Hooks do not supply private reasoning or
the full text of the compacted context. The dashboard cannot recover hooks
that it missed while offline. Resume keeps the history that baqylau recorded.

## Live test

```sh
.venv/bin/python -m pytest -m drift tests/e2e/test_grok.py
```

This test uses the installed account, a temporary trusted directory and
a separate dashboard. It checks a file read, a reply, session end, resume,
a new terminal session and model selection. It sends prompts only to
`muse-ember-1.1`. It selects `grok-4.7` and switches back without a prompt.
Check the [Grok Build price list](https://docs.grok.com/build/agents-window/models-and-pricing)
before a live test. Other scenarios can use additional models.

## Removal

Remove `hooks/baqylau.json` from the Grok home directory. Remove the
`[ui.status_line]` section only if it runs `client/grok_hook.py --status`.
If you move the checkout or Python environment, remove the old command
and run the installer again. Restart Grok.
