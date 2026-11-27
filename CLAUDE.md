# CLAUDE.md
only use ASD-STE100 Simplified Technical English everywhere

Guidance for Claude Code working in this repository.

## What this is

**baqylau** — observability for agent coding sessions.
It watches sessions from several harnesses (Claude Code, Codex), interprets what they do
into one canonical event model, and presents it in a kitty terminal pane and a localhost
web dashboard.


To debug a session bug, use the **`audit-debug` skill**
(`.claude/skills/audit-debug/SKILL.md`) — it has the schema and the known bug shapes.

<Important! HARD RULES. read carefully and follow them!>
only use ASD-STE100 Simplified Technical English everywhere
We care about design and simplicity
Simplicity is not about simplest and quickest approach. Simplicity takes effort and redesign and refactoring and thinking about how in the future this code would be simple to read and to extend.
If you are adding a new feature which does break the simplicity a redesign and refactoring is allowed.
But it should be always asked from the user.
Always think about how to make a code better and simpler to read and to extend.
Do not just focus on the hacky quickest solution. Think about the future and how to make it better.
Communicate with the user and ask for feedback. If you are not sure about a design or a solution, ask for help.
Do not overengineer. Do not add features which are not needed. Do not add features which are not asked for.
Do not reinvent the wheel. If a library or a package exists which does what you need, use it. Do not write your own implementation unless it is ix explicitly asked for.
</Important! HARD RULES. read carefully and follow them!>

## How restart a daemon/dashboard

The main dashboard is owned by its macOS LaunchAgent. Do not use `stop` and
`start` because the LaunchAgent can race the manual process.

```sh
make build-frontend
launchctl kickstart -k gui/$(id -u)/top.zhambyl.baqylau-dashboard
bin/baqylau-dashboard status --port 8377
```

The plist (`~/Library/LaunchAgents/top.zhambyl.baqylau-dashboard.plist`) must
have `ProcessType` set to `Interactive`. Without this key, launchd limits the CPU
and the I/O of the daemon. When an agent runs a heavy build, the interpreter then
falls behind by minutes, and a working session shows as idle.
`kickstart -k` does not read the plist again. After a change to the plist, use
`launchctl bootout gui/$(id -u)/top.zhambyl.baqylau-dashboard` and then
`launchctl bootstrap gui/$(id -u) <plist>`. `launchctl print` must show
`spawn type = interactive (4)`.

## How to profile the daemon with py-spy

On macOS, py-spy must run as root. On this machine, a sudoers rule lets you
run `/usr/local/bin/py-spy` as root with no password. Always use `sudo -n`, so
that a missing rule fails at once and does not wait for a password. Do not use
`.venv/bin/py-spy` with sudo: the rule does not include it.

```sh
pid=$(pgrep -f 'bin/baqylau_dashboard.py serve' | head -1)
sudo -n /usr/local/bin/py-spy dump -p "$pid"
sudo -n /usr/local/bin/py-spy record -p "$pid" -d 20 -r 50 -f raw -o /tmp/baqylau-profile.txt --nonblocking
```

The rule is in `/etc/sudoers.d/py-spy`. The binary is a root-owned copy of
`.venv/bin/py-spy`. If you upgrade py-spy in the venv, the user must copy it
again with `sudo install -o root -g wheel -m 755 .venv/bin/py-spy /usr/local/bin/py-spy`.
