# Testing

`make test` is the whole suite and the only gate that matters before a commit;
`make lint` is the other one (types first, then dead code, then ruff — in that
order, because a cheap gate must never mask an important one).

Most of it is ordinary pytest over the Python tree. Two tiers are not, and both
are referenced from the files themselves, so this page exists to say what they
are and how to run them.

## The Python suite in parallel

`make test-python` runs the Python suite on xdist workers. xdist gives a worker
one test at a time (`--maxschedchunk=1` in `pytest.ini`), and
`tests/parallel_order.py` gives the workers the tests with a longer declared
time limit (`@pytest.mark.timeout`) first. Thus all workers stop at almost the
same time, and no worker runs a queue of long tests at the end alone. A long
test must declare its time limit, also for this order.

The test processes of one run share some files in the temporary directory of
the run (`tests/run_directory.py`): the SDK test wheels, which the first
process builds under a file lock, and the mypy caches of the type checks. A
test must not change the wheels.

## Frontend tests — Vitest and Playwright

The Svelte frontend has two test layers. `make test-frontend` runs strict type
checks, formatting, and Vitest with coverage. The coverage gate applies to the
pure behavior modules and state machines. Playwright covers compiled components
and API boundaries, where statement coverage measures generated component code
instead of useful behavior.

The Playwright setup always builds and stamps the production bundle first. This
applies to `make test-browser`, `npm run test:browser`, and direct Playwright
commands. The tests seed a temporary data directory through the canonical event
pipeline. They then start a second daemon with explicit `--port`, `--data-dir`,
and `--log` values. The suite uses port 8794 by default and runs Chromium and
WebKit. It does not use the normal daemon or its data.

```sh
make test-frontend
make test-browser
cd dashboard/frontend && npm run test:browser -- --project=chromium
```

The browser suite checks the production manifest, CSP console errors, route and
scope transitions, the session feed, agent and monitor drill-downs, the resume
preview focus boundary, structural accessibility, and stable screenshots. The
screenshots keep the existing design visible as an executable contract.

The old hand-written DOM shim had these replacement owners:

- Account alignment: `application/usage-layout.test.ts` and the list snapshot.
- Questions and control outcomes: control translator tests plus the session E2E.
- Dictation: `dictation-controller.svelte.test.ts`.
- Composer liveness, optimistic prompts, and history: reducer tests plus the
  session and parked-session E2E paths.
- Feed scope, grouping, expansion, and trusted markup: feed, session reducer,
  shell fold, and markup tests plus the session snapshot.
- Route order, first-connect cursor, and reload protocol: route, stream decoder,
  and application shell tests plus the production browser boot.
- New-session, header, monitor, and agent interactions: the production browser
  suite in Chromium and WebKit.

Canonical facts remain in `tests/test_canonical_sessiondata*.py`, where the
writers and HTTP response models are cheaper and clearer to test.

## The live-harness suite — `tests/e2e/`, `make test-drift`

This suite is not part of `make test`. Run it on demand. It starts real
applications, launches the real `claude`, `codex`, and `opencode2` programs in isolated
copies of the configured workspace, and uses real tokens. It detects a harness
change that a simulated test cannot detect.

The OpenCode2 test profile selects the native Tavily search provider. This keeps
the fixed-query checks on one provider. The shared scenarios require real search
results and check which worker owns them.

```sh
make test-drift                                        # every scenario
make test-drift E2E="-k codex"                         # one harness
make test-drift E2E="--e2e-model claude-opus-5"        # every scenario, one model
make test-drift E2E="--e2e-data-dir /tmp/drift"        # keep the databases after
make test-drift E2E="--e2e-real-model"                 # use no stored model reply
make test-drift E2E_WORKERS=1                           # isolate one scenario for debug
make terminal-live-e2e                                 # real Kitty journeys, four at a time
make live-e2e                                          # every live layer in one pool
make e2e                                                # every live + browser E2E layer
```

Claude Code sends its model requests through the model cache of its worker
(`tests/e2e/e2e_model_cache.py`). The cache keeps the replies of each Claude
Code version in `~/.cache/baqylau/e2e-model-replies`, and it keeps the last two
versions. A request of a known conversation of the same version gets the
stored reply at once. Another request goes to the model, and the cache stores
its reply. So the first run after an update of Claude Code sends each request
to the model, and a later run of the same version sends only the requests of
new conversations. The key of a request is its conversation and its settings.
It leaves out the parts that tell about the environment: the system prompt, the
tool descriptions, the skills and the Git state at the start. The paths and ids
of each run are replaced in the key, and a stored reply gets the paths and ids
of the new run. The harness, its tools, its terminal and the application stay
real. When a scenario fails, the cache forgets the replies that the scenario
used. A Claude Code in Kitty does not get the address of the cache, so the
Kitty journeys use the model.

Each worker has one private data directory, one automatic port, one Codex home,
one state home, and one Git workspace copy. It cannot use the normal application
on port 8377. It uses the installed harness credentials and hooks. The state home
keeps what a harness writes there out of the files of the person: OpenCode2
records in it the effort that a new session starts with. After a scenario, the
worker restarts its private application only when a check failed or a process
continues to run in one of its PTY windows. The shutdown closes every PTY
process group, so the next scenario gets a new terminal and harness process
boundary. Otherwise the next scenario uses the same application.
The only run-scoped shared resource is a locked, atomic snapshot of read-only
account usage, which prevents every daemon from launching the same native usage
probes. The first worker reads the usage of all harnesses at the same time.

The default is six live scenarios at a time and six frontend browser tests.
The suite is dominated by subprocess, socket, and remote-model waits rather
than Python CPU work. xdist uses separate Python processes, so the GIL does not
serialize them. Dynamic one-test scheduling and a one-test scheduling chunk
keep every scenario independently assignable and prevent fail-fast from leaving
a large preassigned tail. Codex, Claude Code, usage, and automatic-title
scenarios all share this pool. Override `E2E_WORKERS` to measure or stress a
different concurrency level. Use `E2E_WORKERS=1` for installed-daemon cases
because that explicit opt-in suite controls one machine-level resource.

The real Kitty journeys run on four workers. Each worker has its own test
application, so a journey shares only the Kitty program with the other
workers. A launch, a pane or a closed tab on one worker can move the Kitty
focus. So a scenario with the `@terminal_focus` tag runs alone: it takes a
file lock alone, and each other journey shares that lock. A waiting focus
scenario also holds a gate lock, so that no new journey starts before it. In a
worker, `tests/parallel_order.py` puts the focus scenarios before all other
tests. Thus in `make live-e2e` they run at the start, while the other workers
run tests with no terminal. When a worker ends, each process that still works
in its session workspace is killed with a warning: the OpenCode2 beta
(0.0.0-beta-19242) sometimes stays after its tab closed, and then it ignores
SIGHUP and SIGTERM.

`make live-e2e` runs every live layer in one pool of eight workers: the live
scenarios, the real Kitty journeys and the live-browser scenarios. A worker
takes the next test of any layer, so no layer waits for the end of another,
and the first failure stops them all. A worker that runs tests of two layers
keeps one test application for each, and each test checks the pipeline of its
own application. All 139 Claude Code tests passed in 5 min 37 s; the three
layers one after the other took 7 min 23 s. Eight workers kept the median CPU
at 84% of the machine, so more workers only wait for CPU. Override
`LIVE_E2E_WORKERS` for another machine.

`make e2e` is the complete end-to-end gate. It runs audit replay and static
Playwright first, because they spend no tokens: their failure stops the gate
before a model is called. Then it runs `make live-e2e`. The Kitty layer
requires a running Kitty instance with remote control. Its command fails if
that instance cannot be reached. Playwright rebuilds the production
application before its suite. Cases do not share ports, data directories,
harness homes, or workspaces.

The real Kitty journeys need Kitty 0.49.0 or later on macOS. In an older Kitty,
the first closed window whose program used the graphics protocol stops the
signal handling of Kitty ([kitty issue 10436](https://github.com/kovidgoyal/kitty/issues/10436)).
Claude Code queries the graphics protocol at each start. After that, Kitty does
not wait for the program of any closed window, and each one stays as a zombie
process until Kitty exits. One journey run left about 100 of them.

A live run first checks that the user has free processes for its workers
(`tests/e2e/e2e_process_headroom.py`). The system limits the processes of one
user, and an ended process counts until its parent waits for it. When too few
processes are free, the run stops before it starts and names the parent that
keeps the ended processes. Restart that parent, for example Kitty, or use
fewer workers.

`make test-drift` collects only `tests/e2e/test_scenarios.py`, the active live
matrix. Browser drift, real-Kitty, and installed-daemon tests remain separate
explicit commands, so the normal result reports tests that actually ran rather
than a large block of expected skips.

The suite has these layers:

- `api.runtime.DashboardApplication` is the application runtime. The CLI and
  the tests use this same runtime.

- `testkit.process.ApplicationProcess` owns only the child process and its
  process signals. It does not send HTTP requests, read logs, or read a
  database.

- `sdk.BaqylauClient` is the typed client. Its resources launch and control
  sessions, read application state, and read structured diagnostics. Test code
  does not use raw GET and POST operations.

- A session snapshot reads the aggregate first. It then reads all feed pages at
  the aggregate cursor. Thus, all data in the snapshot is from one boundary.

- A wait for a session state reads the snapshot again at once after a change
  of the session: between two reads it keeps the session stream open. It reads
  again at the latest after one second.

- `testkit.references` stores scenario names such as `"greeting"`,
  `"hello command"`, and `"ticker actor"`. A selector must find exactly one
  product identity before it binds a name. Zero matches cause a wait. More than
  one match causes an immediate failure.

- Step modules separate actions, reference acquisition, and checks. A `Then`
  step checks one fact. Time limits are in `testkit.policy`, not in feature
  text.

A scenario names the worker it wants: `the lead`, `the subagent`, `the named
subagent`, `the background subagent`, or `the foreground subagent`. A subagent
is left to run unless the scenario asks for a foreground one, and `the subagent`
is the background one. Every harness supports both, but each one asks for it
with a different native argument, so the scenario states the wanted behaviour
and `testkit.work_delegation` holds the native wording.

Each E2E scenario must test all discovered harnesses. If a harness cannot
support the behavior, put one machine-readable comment in the scenario:

```gherkin
    # Harness limit: claude_code only. Only Claude Code supports monitors.
```

Use `codex only` for a Codex-only scenario. Use `no harness` for an
infrastructure scenario that does not start a harness. The reason must end with
a period. Put the same comment directly above a direct Python E2E test. The
architecture tests compare each feature comment with its Examples rows. They
also get the complete harness set from the plugin declarations. Thus, a new harness makes
each shared scenario fail until its Examples table includes the new harness.

The suite does not read application logs or databases. Each scenario records a
diagnostic checkpoint before it starts. At signoff, it closes each active
session, checks that the session and all actors are finished, waits for the raw,
canonical, and reaction pipelines to drain, and restarts the isolated daemon.
The diagnostic report must show a verdict for every raw event, no unknown or
failed interpretation, and no audit error. A second report applies to the
complete test run.

Usage is global, so usage cases do not create a session. Storage migrations are
white-box repository tests and do not run as live Gherkin cases. A future
browser suite can reuse the application process, typed client, and named
references.

## `notify_sink.py`

`tests/notify_sink.py` stands in for the external notify script, so the
notification paths can be exercised without reaching a phone. Nothing to run; it
is wired by the fixtures that need it.
