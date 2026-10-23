// Copyright (c) 2026 Zhambyl Yermagambet
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import plugin from "../../harness/impl/opencode2/native.mjs";
import { shellCapture } from "../../harness/impl/opencode2/native_shells.mjs";
import { contextCapture } from "../../harness/impl/opencode2/native_context.mjs";
import { registerAttachments } from "../../harness/impl/opencode2/native_attachments.mjs";
import { registerUsage } from "../../harness/impl/opencode2/native_usage.mjs";
import { registerTerminal } from "../../harness/impl/opencode2/native_terminal.mjs";

test("model discovery keeps all enabled Go models and native variants", async () => {
  const models = [
    { id: "high-only", name: "High only", providerID: "opencode-go", enabled: true, variants: [{ id: "high" }] },
    { id: "no-effort", name: "No effort", providerID: "opencode-go", enabled: true, variants: [] },
    { id: "disabled", providerID: "opencode-go", enabled: false },
    { id: "other-provider", providerID: "other", enabled: true },
  ];
  let handlers;
  await registerUsage({
    rpc: { register: async (_contract, methods) => { handlers = methods; } },
    catalog: { model: { list: async () => ({ data: models }) } },
  });
  assert.deepEqual(await handlers.models(), { models: [
    { id: "high-only", name: "High only", variants: [{ id: "high" }] },
    { id: "no-effort", name: "No effort", variants: [] },
  ] });
});

test("usage reads limits with the sign-in that the Go provider names", async (context) => {
  const usage = { rolling: { percent: 6, resetsAt: "2026-10-23T23:20:49.000Z" } };
  context.mock.method(globalThis, "fetch", async () => Response.json({ usage }));
  let handlers;
  await registerUsage({
    rpc: { register: async (_contract, methods) => { handlers = methods; } },
    catalog: { provider: { get: async ({ providerID }) => ({ data: providerID === "opencode-go"
      ? { integrationID: "opencode", headers: { "x-opencode-org-id": "org_one" } } : undefined }) } },
    integration: { connection: {
      active: async (integrationID) => integrationID === "opencode" ? { type: "credential", id: "cred_one" } : undefined,
      resolve: async () => ({ type: "oauth", access: "access-one", refresh: "refresh-one", expires: 0 }),
    } },
  });
  assert.deepEqual(await handlers.usage(), { status: 200, usage });
  const [url, request] = globalThis.fetch.mock.calls[0].arguments;
  assert.equal(url, "https://opencode.ai/zen/go/v1/usage");
  assert.deepEqual(request.headers, { "x-opencode-org-id": "org_one", Authorization: "Bearer access-one" });
});

test("text admission keeps the prompt and sends file content once", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-attachment-"));
  context.after(() => rm(directory, { recursive: true }));
  const path = join(directory, "context.txt");
  await writeFile(path, "The calibration code is 731.");
  const hooks = new Map();
  const attachments = await registerAttachments({session: {
    hook: async (name, callback) => { hooks.set(name, callback); return {dispose: async () => {}}; },
  }});
  context.after(() => attachments.dispose());
  const text = "Read the attached file.";
  const input = {text, files: [{uri: new URL(`file://${path}`).href, name: "context.txt", mediaType: "text/plain"}]};
  const event = {prompt: {text: `/baqylau-attach ${Buffer.from(JSON.stringify(input)).toString("base64")}`}};
  const repeated = structuredClone(event);
  await hooks.get("prompt")(event);
  await hooks.get("prompt")(repeated);
  assert.ok(event.prompt.text.includes("The calibration code is 731."));
  assert.equal(attachments.originalText(event.prompt.text), text);
  assert.equal(attachments.originalText(repeated.prompt.text), text);
  assert.equal(event.prompt.files[0].name, "context.txt");
  const renderedFile = "\n\nAttached file: context.txt\n\nThe calibration code is 731.";
  const messages = [{role: "user", content: [
    {type: "text", text: event.prompt.text},
    {type: "text", text: renderedFile, metadata: {attachment: {name: "context.txt"}}},
  ]}];
  hooks.get("context")({messages});
  assert.equal(messages[0].content.length, 1);
  assert.equal(messages[0].content[0].text.match(/The calibration code is 731\./g).length, 1);
});

test("slow hook delivery does not delay event capture", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-test-"));
  context.after(() => rm(directory, { recursive: true }));
  const records = (await readFile(new URL("../e2e/fixtures/audit_opencode2_greeting.jsonl", import.meta.url), "utf8"))
    .trim().replaceAll("session-one", "ses_nativeE2E").split("\n").map(JSON.parse);
  const replies = [];
  context.mock.method(globalThis, "fetch", () => new Promise((resolve) => replies.push(resolve)));
  const consumed = Promise.withResolvers();
  const close = await plugin.setup({
    location: records[0].session.location,
    rpc: {
      register: async (contract, handlers) => {
        if (contract.id === "baqylau.terminal") {
          await handlers.attach({ sessionID: "ses_nativeE2E", windowID: "731", processID: 732 });
        }
        return { dispose: async () => {} };
      },
    },
    options: { logDirectory: directory, endpoint: "http://127.0.0.1:1/test" },
    session: { hook: async () => ({ dispose: async () => {} }), get: async () => records[0].session },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: {
      async *subscribe() {
        for (const record of records) yield record.event;
        consumed.resolve();
      },
    },
  });
  await consumed.promise;
  const saved = (await readFile(join(directory, "ses_nativeE2E.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  assert.equal(saved.length, records.length + 1);
  assert.equal(saved.find((record) => record.message)?.message, "Hi");
  assert.equal(saved.at(-1).event.type, "session.execution.succeeded");
  assert.equal(replies.length, 3);
  assert.equal(globalThis.fetch.mock.calls[0].arguments[1].headers["X-Baqylau-Client-Process"], "732");
  assert.equal(globalThis.fetch.mock.calls[0].arguments[1].headers["X-Baqylau-Terminal-Window"], "731");
  for (const reply of replies) reply(new Response(""));
  await close();
});

test("a child keeps the turn that asked for its work", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-child-"));
  context.after(() => rm(directory, { recursive: true }));
  const sessions = {
    ses_parent: { id: "ses_parent", location: { directory: "/projects/one" } },
    ses_child: { id: "ses_child", parentID: "ses_parent", location: { directory: "/projects/one" } },
  };
  const events = [
    { id: "evt_parent_turn", type: "session.execution.started", data: { sessionID: "ses_parent" } },
    { id: "evt_child_turn", type: "session.execution.started", data: { sessionID: "ses_child" } },
    { id: "evt_parent_end", type: "session.execution.succeeded", data: { sessionID: "ses_parent" } },
    { id: "evt_notice_turn", type: "session.execution.started", data: { sessionID: "ses_parent" } },
    { id: "evt_child_step", type: "session.step.ended", data: { sessionID: "ses_child" } },
  ];
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const consumed = Promise.withResolvers();
  const close = await plugin.setup({
    location: { directory: "/projects/one" },
    rpc: { register: async () => ({ dispose: async () => {} }) },
    options: { logDirectory: directory, endpoint: "http://127.0.0.1:1/test" },
    session: { hook: async () => ({ dispose: async () => {} }), get: async ({ sessionID }) => sessions[sessionID] },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: {
      async *subscribe() {
        for (const event of events) yield event;
        consumed.resolve();
      },
    },
  });
  await consumed.promise;
  const saved = (await readFile(join(directory, "ses_parent.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  // The child outlives the turn that asked for its work. The notification turn
  // that the parent starts after it must not take the work of that child.
  assert.deepEqual(saved.map((record) => [record.event.id, record.turn_id]), [
    ["evt_parent_turn", "evt_parent_turn"],
    ["evt_child_turn", "evt_parent_turn"],
    ["evt_parent_end", "evt_parent_turn"],
    ["evt_notice_turn", "evt_notice_turn"],
    ["evt_child_step", "evt_parent_turn"],
  ]);
  await close();
});

test("only a notice that a turn began for is kept", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-notice-"));
  context.after(() => rm(directory, { recursive: true }));
  const item = { type: "synthetic", payload: { text: "<subagent>done</subagent>" } };
  const events = [
    { id: "evt_wake_queued", created: 100, type: "session.inbox.enqueued", data: { sessionID: "ses_parent", inboxID: "box_wake", item } },
    { id: "evt_wake_turn", created: 200, type: "session.execution.started", data: { sessionID: "ses_parent" } },
    { id: "evt_wake_given", created: 210, type: "session.inbox.delivered", data: { sessionID: "ses_parent", inboxID: "box_wake" } },
    { id: "evt_join_queued", created: 300, type: "session.inbox.enqueued", data: { sessionID: "ses_parent", inboxID: "box_join", item } },
    { id: "evt_join_given", created: 310, type: "session.inbox.delivered", data: { sessionID: "ses_parent", inboxID: "box_join" } },
  ];
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const consumed = Promise.withResolvers();
  const close = await plugin.setup({
    location: { directory: "/projects/one" },
    rpc: { register: async () => ({ dispose: async () => {} }) },
    options: { logDirectory: directory, endpoint: "http://127.0.0.1:1/test" },
    session: { hook: async () => ({ dispose: async () => {} }), get: async () => ({ id: "ses_parent", location: { directory: "/projects/one" } }) },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: {
      async *subscribe() {
        for (const event of events) yield event;
        consumed.resolve();
      },
    },
  });
  await consumed.promise;
  const saved = (await readFile(join(directory, "ses_parent.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  // The second notice arrives in the turn that the first one began. That turn
  // answers it without a turn of its own.
  assert.deepEqual(saved.map((record) => [record.event.id, record.notice]), [
    ["evt_wake_queued", null],
    ["evt_wake_turn", null],
    ["evt_wake_given", "<subagent>done</subagent>"],
    ["evt_join_queued", null],
    ["evt_join_given", null],
  ]);
  await close();
});

for (const exitFirst of [false, true]) {
  test(`background exit keeps its original turn; exit first: ${exitFirst}`, () => {
    const capture = shellCapture();
    const record = {
      root_id: "ses_parent", turn_id: "turn_original", session: { id: "ses_child", parentID: "ses_parent" },
      tool: { name: "shell", input: { command: "sleep 30; echo done", background: true } },
      event: { type: "session.tool.success", data: { id: "call_original", metadata: { shellID: "sh_one", status: "running" } } },
    };
    const exit = { id: "event_exit", type: "shell.exited", data: { id: "sh_one", exit: 0, status: "exited" } };
    capture.observe({ type: "shell.created", data: { info: { id: "sh_one", status: "running", file: "/tmp/output" } } });
    capture.bind({ ...record, event: { ...record.event, type: "session.tool.progress" } });
    const first = exitFirst ? capture.observe(exit) : capture.bind(record);
    const completed = exitFirst ? capture.bind(record) : capture.observe(exit);
    assert.equal(first, null);
    assert.equal(completed.root_id, "ses_parent");
    assert.equal(completed.session.id, "ses_child");
    assert.equal(completed.turn_id, "turn_original");
    assert.equal(completed.shell.call_id, "call_original");
    assert.equal(completed.shell.exit, 0);
    assert.equal(capture.observe(exit), null);
  });
}

test("step context keeps each actor's model and reuses its catalog", async () => {
  let reads = 0;
  const capture = contextCapture({ catalog: { model: { list: async () => {
    reads += 1;
    return { data: [
      { providerID: "provider", id: "large", limit: { context: 1000000 } },
      { providerID: "provider", id: "small", limit: { context: 100000 } },
    ] };
  } } } });
  await capture({ type: "session.step.started", data: { sessionID: "lead", assistantMessageID: "one", model: { providerID: "provider", id: "large" } } });
  await capture({ type: "session.step.started", data: { sessionID: "child", assistantMessageID: "two", model: { providerID: "provider", id: "small" } } });
  const child = await capture({ type: "session.step.ended", data: { assistantMessageID: "two" } });
  const lead = await capture({ type: "session.step.ended", data: { assistantMessageID: "one" } });
  assert.equal(child.window_tokens, 100000);
  assert.equal(lead.window_tokens, 1000000);
  assert.equal(child.model.id, "small");
  assert.equal(lead.model.id, "large");
  assert.equal(reads, 1);
});

test("each location records only its own root sessions", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-location-"));
  context.after(() => rm(directory, { recursive: true }));
  const consumed = Promise.withResolvers();
  const close = await plugin.setup({
    location: { directory: "/projects/one" },
    rpc: { register: async () => ({ dispose: async () => {} }) },
    options: { logDirectory: directory },
    session: { hook: async () => ({ dispose: async () => {} }), get: async () => ({ id: "ses_other", location: { directory: "/projects/two" } }) },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: {
      async *subscribe() {
        yield { id: "evt_other", type: "session.execution.started", data: { sessionID: "ses_other" } };
        consumed.resolve();
      },
    },
  });
  await consumed.promise;
  await assert.rejects(readFile(join(directory, "ses_other.jsonl")), { code: "ENOENT" });
  await close();
});

async function capture(directory, location, events, get) {
  const consumed = Promise.withResolvers();
  const close = await plugin.setup({
    location: { directory: location },
    rpc: { register: async () => ({ dispose: async () => {} }) },
    options: { logDirectory: directory, endpoint: "http://127.0.0.1:1/test" },
    session: { hook: async () => ({ dispose: async () => {} }), get },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: {
      async *subscribe() {
        for (const event of events) yield event;
        consumed.resolve();
      },
    },
  });
  await consumed.promise;
  return close;
}

test("a moved session is written once, in its turn, at its new location", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-moved-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const main = "/projects/moved";
  const worktree = "/projects/moved/.claude/worktrees/one";
  const session = { id: "ses_moved", location: { directory: main } };
  const before = [
    { id: "evt_moved_turn", type: "session.execution.started", data: { sessionID: "ses_moved" } },
    { id: "evt_moved_move", type: "session.moved", data: { sessionID: "ses_moved", location: { directory: worktree } } },
  ];
  const after = [
    { id: "evt_moved_input", type: "session.tool.input.started", data: { sessionID: "ses_moved", id: "call_edit", name: "edit" } },
    { id: "evt_moved_edit", type: "session.tool.called", data: { sessionID: "ses_moved", id: "call_edit", input: { path: "a.py" } } },
    { id: "evt_moved_end", type: "session.execution.succeeded", data: { sessionID: "ses_moved" } },
  ];
  // The server loads the instance of the new location after the move.
  const closeMain = await capture(directory, main, [...before, ...after], async () => structuredClone(session));
  session.location = { directory: worktree };
  const closeWorktree = await capture(directory, worktree, after, async () => structuredClone(session));
  const saved = (await readFile(join(directory, "ses_moved.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  assert.deepEqual(saved.map((record) => [record.event.id, record.session.location.directory, record.turn_id]), [
    ["evt_moved_turn", main, "evt_moved_turn"],
    ["evt_moved_move", worktree, "evt_moved_turn"],
    ["evt_moved_input", worktree, "evt_moved_turn"],
    ["evt_moved_edit", worktree, "evt_moved_turn"],
    ["evt_moved_end", worktree, "evt_moved_turn"],
  ]);
  await closeMain();
  await closeWorktree();
});

test("a child that a shell notice wakes after its assignment has no turn", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-rewake-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const sessions = {
    ses_rewake: { id: "ses_rewake", location: { directory: "/projects/rewake" } },
    ses_rewakeChild: { id: "ses_rewakeChild", parentID: "ses_rewake", location: { directory: "/projects/rewake" } },
  };
  const child = (id, type) => ({ id, type, data: { sessionID: "ses_rewakeChild" } });
  const root = (id, type) => ({ id, type, data: { sessionID: "ses_rewake" } });
  const assign = (id, type) => ({ id, type, data: { sessionID: "ses_rewake", id: "call_assign", metadata: { sessionID: "ses_rewakeChild" } } });
  const close = await capture(directory, "/projects/rewake", [
    root("evt_rewake_first", "session.execution.started"),
    { id: "evt_rewake_input", type: "session.tool.input.started", data: { sessionID: "ses_rewake", id: "call_assign", name: "subagent" } },
    child("evt_rewake_child", "session.execution.started"),
    assign("evt_rewake_assign", "session.tool.progress"),
    child("evt_rewake_child_end", "session.execution.succeeded"),
    assign("evt_rewake_assigned", "session.tool.success"),
    root("evt_rewake_first_end", "session.execution.succeeded"),
    // The notice of the child starts a new root turn. In that turn, the
    // background shell of the child ends and wakes the child.
    root("evt_rewake_second", "session.execution.started"),
    child("evt_rewake_woken", "session.execution.started"),
    child("evt_rewake_woken_end", "session.execution.succeeded"),
    root("evt_rewake_second_end", "session.execution.succeeded"),
  ], async ({ sessionID }) => structuredClone(sessions[sessionID]));
  const saved = (await readFile(join(directory, "ses_rewake.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  const turns = Object.fromEntries(saved.map((record) => [record.event.id, record.turn_id]));
  assert.equal(turns.evt_rewake_child_end, "evt_rewake_first");
  assert.equal(turns.evt_rewake_woken, null);
  assert.equal(turns.evt_rewake_woken_end, null);
  assert.equal(turns.evt_rewake_second_end, "evt_rewake_second");
  await close();
});

test("an interrupted step keeps its text and its context", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-failed-step-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const session = { id: "ses_failedStep", location: { directory: "/projects/one" } };
  const step = { sessionID: "ses_failedStep", assistantMessageID: "msg_step" };
  const close = await capture(directory, "/projects/one", [
    { id: "evt_turn", type: "session.execution.started", data: { sessionID: "ses_failedStep" } },
    { id: "evt_step", type: "session.step.started", data: { ...step, model: { id: "small", providerID: "local" } } },
    { id: "evt_text", type: "session.text.ended", data: { ...step, text: "Fixes are applied." } },
    { id: "evt_failed", type: "session.step.failed", data: { ...step, error: { type: "aborted", message: "Step interrupted" } } },
  ], async () => structuredClone(session));
  const saved = (await readFile(join(directory, "ses_failedStep.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  const failed = saved.find((record) => record.event.id === "evt_failed");
  assert.equal(failed.message, "Fixes are applied.");
  assert.equal(failed.context.model.id, "small");
  await close();
});

async function terminalPlugin(context) {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-runs-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const location = { directory: "/projects/one" };
  let terminal;
  const close = await plugin.setup({
    location,
    rpc: {
      register: async (contract, handlers) => {
        if (contract.id === "baqylau.terminal") terminal = handlers;
        return { dispose: async () => {} };
      },
    },
    options: { logDirectory: directory, endpoint: "http://127.0.0.1:1/test" },
    session: { hook: async () => ({ dispose: async () => {} }), get: async ({ sessionID }) => ({ id: sessionID, location }) },
    catalog: { model: { list: async () => ({ data: [] }) } },
    event: { async *subscribe() {} },
  });
  return {
    close,
    show: (sessionID, windowID) => terminal.attach({ sessionID, windowID, processID: 732 }),
    hooks: () => globalThis.fetch.mock.calls.map((call) => JSON.parse(call.arguments[1].body))
      .map((record) => [record.root_id, record.event.type.replace("baqylau.terminal.", ""), record.terminal_run]),
  };
}

test("a terminal that shows a session again starts a new run of it", async (context) => {
  const terminal = await terminalPlugin(context);
  await terminal.show("ses_one", "731");
  await terminal.show("ses_one", "731");
  await terminal.show("ses_two", "731");
  await terminal.show("ses_one", "731");
  const hooks = terminal.hooks();
  const [first, again, left, other, otherLeft, back] = hooks;
  assert.equal(hooks.length, 6);
  assert.deepEqual(again, first);
  assert.deepEqual(left, ["ses_one", "detached", first[2]]);
  assert.deepEqual(otherLeft, ["ses_two", "detached", other[2]]);
  assert.deepEqual(back.slice(0, 2), ["ses_one", "attached"]);
  assert.notEqual(back[2], first[2]);
  await terminal.close();
});

test("a session that one terminal leaves starts a new run in another terminal", async (context) => {
  const terminal = await terminalPlugin(context);
  await terminal.show("ses_one", "731");
  await terminal.show("ses_one", "831");
  await terminal.show("ses_two", "831");
  await terminal.show("ses_one", "731");
  const [first, , left, , back] = terminal.hooks();
  assert.equal(left[1], "detached");
  assert.deepEqual(back.slice(0, 2), ["ses_one", "attached"]);
  assert.notEqual(back[2], first[2]);
  await terminal.close();
});

class SessionNotFound extends Error {
  constructor(sessionID) {
    super(`Session not found: ${sessionID}`);
    this.name = "Session.NotFoundError";
  }
}

// The native Session.get fails for a session that has no row, for example after a delete.
const nativeSessions = (sessions) => async ({ sessionID }) => {
  if (!sessions[sessionID]) throw new SessionNotFound(sessionID);
  return structuredClone(sessions[sessionID]);
};

test("an event that fails does not stop the log of the other events", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-deleted-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  const errors = [];
  context.mock.method(console, "error", (...args) => errors.push(args.map(String).join(" ")));
  const alive = (id, type) => ({ id, type, data: { sessionID: "ses_alive" } });
  const close = await capture(directory, "/projects/one", [
    alive("evt_alive_turn", "session.execution.started"),
    // Session.remove removes the row, and then it sends `session.deleted`.
    { id: "evt_deleted", type: "session.deleted", data: { sessionID: "ses_deleted" } },
    // An event of a session that is gone fails alone.
    { id: "evt_gone", type: "session.step.started", data: { sessionID: "ses_gone" } },
    alive("evt_alive_end", "session.execution.succeeded"),
    alive("evt_alive_next", "session.execution.started"),
  ], nativeSessions({ ses_alive: { id: "ses_alive", location: { directory: "/projects/one" } } }));
  const saved = (await readFile(join(directory, "ses_alive.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  assert.deepEqual(saved.map((record) => record.event.id), ["evt_alive_turn", "evt_alive_end", "evt_alive_next"]);
  assert.equal(errors.length, 1);
  assert.match(errors[0], /Baqylau event capture failed session.step.started/);
  await close();
});

test("a form that waits for a person is saved with its form", async (context) => {
  const directory = await mkdtemp(join(tmpdir(), "baqylau-native-form-"));
  context.after(() => rm(directory, { recursive: true }));
  context.mock.method(globalThis, "fetch", async () => new Response(""));
  // Web search asks for consent with a form. Only the form names its session.
  const form = {
    id: "frm_search", sessionID: "ses_form", title: "Web Search", metadata: { kind: "websearch.provider" },
    fields: [{ key: "choice", type: "string", options: [{ value: "allow", label: "Allow search via Exa" }] }],
  };
  const close = await capture(directory, "/projects/one", [
    { id: "evt_form_turn", type: "session.execution.started", data: { sessionID: "ses_form" } },
    { id: "evt_form_created", type: "form.created", data: { form } },
    { id: "evt_form_replied", type: "form.replied", data: { id: "frm_search", sessionID: "ses_form", answer: { choice: "allow" } } },
  ], nativeSessions({ ses_form: { id: "ses_form", location: { directory: "/projects/one" } } }));
  const saved = (await readFile(join(directory, "ses_form.jsonl"), "utf8"))
    .trim().split("\n").map(JSON.parse);
  assert.deepEqual(saved.map((record) => [record.event.type, record.form?.id ?? null, record.turn_id]), [
    ["session.execution.started", null, "evt_form_turn"],
    ["form.created", "frm_search", "evt_form_turn"],
    ["form.replied", "frm_search", "evt_form_turn"],
  ]);
  await close();
});

async function terminalModule(sessions) {
  let handlers;
  const saved = [];
  const sent = [];
  const terminal = await registerTerminal({
    location: { directory: "/projects/one" },
    rpc: { register: async (_contract, methods) => { handlers = methods; return { dispose: async () => {} }; } },
    session: { get: nativeSessions(sessions) },
  }, async (record) => saved.push(record), { send: (record) => sent.push(record) });
  const turn = (sessionID, type) => terminal.send({ root_id: sessionID, event: { type, data: { sessionID } } });
  const kinds = (records) => records.map((record) => [
    record.root_id, record.event.type.replace("baqylau.terminal.", ""), record.terminal_run,
  ]);
  return {
    show: (sessionID) => handlers.attach({ sessionID, windowID: "731", processID: 732 }),
    started: (sessionID) => turn(sessionID, "session.execution.started"),
    ended: (sessionID) => turn(sessionID, "session.execution.succeeded"),
    runs: () => kinds(saved),
    hooks: () => kinds(sent),
    close: () => terminal.close(),
  };
}

test("a terminal can show a new session after its shown session is deleted", async () => {
  const sessions = {
    ses_one: { id: "ses_one", location: { directory: "/projects/one" } },
    ses_two: { id: "ses_two", location: { directory: "/projects/one" } },
  };
  const terminal = await terminalModule(sessions);
  await terminal.show("ses_one");
  delete sessions.ses_one;
  await terminal.show("ses_two");
  const [first, left, next] = terminal.runs();
  assert.deepEqual(left, ["ses_one", "detached", first[2]]);
  assert.deepEqual(next.slice(0, 2), ["ses_two", "attached"]);
  await terminal.close();
});

const twoTabs = () => ({
  ses_one: { id: "ses_one", location: { directory: "/projects/one" } },
  ses_two: { id: "ses_two", location: { directory: "/projects/one" } },
});

test("a session in a background tab keeps its run after its turn ends", async () => {
  const terminal = await terminalModule(twoTabs());
  await terminal.show("ses_one");
  await terminal.started("ses_one");
  // The person shows the other tab. The turn of the first tab goes on.
  await terminal.show("ses_two");
  await terminal.ended("ses_one");
  // A native notice, for example a background child that ends, starts a new
  // turn in the background tab. Baqylau must read it.
  await terminal.started("ses_one");
  assert.deepEqual(terminal.runs().map(([session, kind]) => [session, kind]), [
    ["ses_one", "attached"], ["ses_two", "attached"],
  ]);
  const [first] = terminal.runs();
  assert.deepEqual(terminal.hooks().filter(([session]) => session === "ses_one").slice(-2), [
    ["ses_one", "session.execution.succeeded", first[2]],
    ["ses_one", "session.execution.started", first[2]],
  ]);
  await terminal.close();
});

test("a background tab that is shown again starts a new run", async () => {
  const terminal = await terminalModule(twoTabs());
  await terminal.show("ses_one");
  await terminal.started("ses_one");
  await terminal.show("ses_two");
  await terminal.show("ses_one");
  await terminal.ended("ses_one");
  const runs = terminal.runs();
  assert.deepEqual(runs.map(([session, kind]) => [session, kind]), [
    ["ses_one", "attached"], ["ses_two", "attached"], ["ses_two", "detached"], ["ses_one", "attached"],
  ]);
  // Baqylau starts the new run, so it gives the window to this session again.
  assert.notEqual(runs[3][2], runs[0][2]);
  assert.deepEqual(terminal.hooks().at(-1), ["ses_one", "session.execution.succeeded", runs[3][2]]);
  await terminal.close();
});
