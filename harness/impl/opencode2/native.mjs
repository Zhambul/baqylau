// Copyright (c) 2026 Zhambyl Yermagambet
// Keep native events in a local log before Baqylau reads them.
import { appendFile, mkdir } from "node:fs/promises";
import { join } from "node:path";
import { homedir } from "node:os";
import { delivery } from "./delivery.mjs";
import { shellCapture } from "./native_shells.mjs";
import { contextCapture } from "./native_context.mjs";
import { registerUsage } from "./native_usage.mjs";
import { registerTerminal } from "./native_terminal.mjs";
import { registerAttachments } from "./native_attachments.mjs";

// One server process loads one instance of this plugin for each location,
// and all instances share this module. A session that moves to another
// location goes on in the instance of that location, in the same turn, so the
// state of each session is kept here and not in one instance.
const turns = new Map();
const owners = new Map();
// The subagent call that assigned each child, and the children whose
// assignment ended. A notice can wake such a child later, and that work belongs
// to no turn until a new call assigns the child again.
const assignedBy = new Map();
const ended = new Set();
const inbox = new Map();
const messages = new Map();
const results = new Map();
const tools = new Map();
// The open forms that wait for a person, by form ID. A reply names only the
// form ID, so its record takes the form from here.
const forms = new Map();
const EXECUTION_ENDS = ["session.execution.succeeded", "session.execution.failed", "session.execution.interrupted"];

export default {
  id: "baqylau",
  async setup(context) {
    const usage = await registerUsage(context);
    const attachments = await registerAttachments(context);
    const dataDirectory = process.env.BAQYLAU_DATA_DIR ?? join(homedir(), ".local/share/baqylau");
    const directory = context.options.logDirectory ?? process.env.BAQYLAU_OPENCODE_LOG_DIR ?? join(dataDirectory, "opencode2");
    await mkdir(directory, { recursive: true, mode: 0o700 });
    const abort = new AbortController();
    const port = process.env.BAQYLAU_DASHBOARD_PORT ?? "8377";
    const notification = delivery(context.options.endpoint ?? `http://127.0.0.1:${port}/api/harnesses/opencode2/hooks`);
    const sessions = new Map();
    const shells = shellCapture();
    const stepContext = contextCapture(context);
    const save = (record) => appendFile(join(directory, `${record.root_id}.jsonl`), `${JSON.stringify({ ...record, server_process_id: process.pid })}\n`, { mode: 0o600 });
    const terminal = await registerTerminal(context, save, notification);
    const capture = async (event) => {
      const completed = shells.observe(event);
      if (completed) await save(completed);
      // The native row of a deleted session is gone, and Baqylau does not use the event.
      if (event.type === "session.deleted") return;
      // A new form keeps its session inside the form.
      const sessionID = event.data?.sessionID ?? event.data?.form?.sessionID;
      if (!sessionID || !/^ses_[a-zA-Z0-9]+$/.test(sessionID)) return;
      if (!sessions.has(sessionID)) {
        const known = await context.session.get({ sessionID });
        sessions.set(sessionID, known);
        // A child that has no turn of its own belongs to the turn that asked
        // for its work. A background child outlives that turn, so the turn
        // running in the root cannot answer for it: by then the root already
        // runs the notification turn.
        if (known.parentID && !ended.has(sessionID)) {
          owners.set(sessionID, turns.get(known.parentID)?.id ?? owners.get(known.parentID) ?? null);
        }
      }
      let root = sessions.get(sessionID);
      while (root.parentID) {
        if (!sessions.has(root.parentID)) sessions.set(root.parentID, await context.session.get({ sessionID: root.parentID }));
        root = sessions.get(root.parentID);
      }
      // A shared server loads one plugin instance for each location. Its
      // event stream includes other locations, which have their own writer.
      const writes = root.location.directory === context.location.directory;
      // After a move, the instance of the new location writes the session.
      if (event.type === "session.moved") {
        const location = event.data.location ?? (await context.session.get({ sessionID })).location;
        sessions.set(sessionID, { ...sessions.get(sessionID), location });
      }
      if (!writes) return;
      if (event.type === "session.execution.started") turns.set(sessionID, { id: event.id, at: event.created });
      const toolKey = `${sessionID}:${event.data.id}`;
      if (event.type === "session.tool.input.started") tools.set(toolKey, { name: event.data.name });
      if (event.type === "session.tool.called" && tools.has(toolKey)) tools.get(toolKey).input = event.data.input;
      const assigned = tools.get(toolKey)?.name === "subagent" ? event.data.metadata?.sessionID : undefined;
      if (assigned && assignedBy.get(assigned) !== toolKey) {
        assignedBy.set(assigned, toolKey);
        // A new assignment of a child that ended belongs to the turn that asks for it.
        if (ended.delete(assigned)) owners.set(assigned, turns.get(sessionID)?.id ?? owners.get(sessionID) ?? null);
      }
      if (event.type === "form.created") forms.set(event.data.form.id, event.data.form);
      const form = event.type.startsWith("form.") ? forms.get(event.data.form?.id ?? event.data.id) : undefined;
      if (event.type === "session.inbox.enqueued") inbox.set(event.data.inboxID, {
        item: event.data.item,
        at: event.created,
        prompt: attachments.originalText(event.data.item?.payload?.text),
      });
      if (event.type === "session.text.ended") {
        const previous = messages.get(event.data.assistantMessageID) ?? "";
        messages.set(event.data.assistantMessageID, previous + event.data.text);
      }
      // An interrupt ends a step with `session.step.failed`. Its text already ended.
      const stepEnded = ["session.step.ended", "session.step.failed"].includes(event.type);
      if (stepEnded) results.set(sessionID, messages.get(event.data.assistantMessageID) ?? null);
      // A native notice wakes the root without a prompt. It is kept apart from
      // the text a person sends, and only a notice that a turn BEGAN FOR is
      // kept at all: a finished background child announces itself in a turn
      // that still runs too, and that notice starts nothing.
      const delivered = event.type === "session.inbox.delivered" ? inbox.get(event.data.inboxID) : undefined;
      const woke = delivered !== undefined && (turns.get(sessionID)?.at ?? 0) > delivered.at;
      const record = {
        event,
        session: sessions.get(sessionID),
        root_id: root.id,
        // The work of a child belongs to the turn that asked for it, so a
        // child keeps the turn of its parent and not a turn of its own.
        turn_id: ended.has(sessionID) ? null : owners.get(sessionID) ?? turns.get(root.id)?.id ?? null,
        prompt: delivered?.item?.type === "user" ? delivered.prompt ?? null : null,
        attachment_names: (delivered?.item?.payload?.files ?? []).map((file) => file.name ?? "attachment"),
        notice: woke && delivered.item?.type !== "user" ? delivered.item?.payload?.text ?? null : null,
        message: stepEnded || event.type.startsWith("session.execution.") ? results.get(sessionID) ?? null : null,
        tool: tools.get(toolKey) ?? null,
        context: await stepContext(event),
        ...(form === undefined ? {} : { form }),
      };
      const earlyCompletion = shells.bind(record);
      await save(record);
      if (earlyCompletion) await save(earlyCompletion);
      if (sessionID === root.id && (event.type === "session.execution.started" || EXECUTION_ENDS.includes(event.type))) {
        await terminal.send(record);
      }
      if (["form.replied", "form.cancelled"].includes(event.type)) forms.delete(event.data.id);
      if (event.type === "session.inbox.delivered") inbox.delete(event.data.inboxID);
      if (stepEnded) messages.delete(event.data.assistantMessageID);
      if (["session.tool.success", "session.tool.failed"].includes(event.type)) tools.delete(toolKey);
      if (EXECUTION_ENDS.includes(event.type)) {
        if (sessions.get(sessionID)?.parentID) ended.add(sessionID);
        sessions.delete(sessionID);
        turns.delete(sessionID);
        owners.delete(sessionID);
        results.delete(sessionID);
      }
    };
    // One event that fails, for example for a session that is gone, must not
    // stop the log of the other events and sessions.
    const consume = async () => {
      for await (const event of context.event.subscribe({ signal: abort.signal })) {
        try {
          await capture(event);
        } catch (error) {
          console.error("Baqylau event capture failed", event.type, error);
        }
      }
    };
    const task = consume();
    task.catch((error) => {
      if (!abort.signal.aborted) console.error("Baqylau event log failed", error);
    });
    return async () => {
      abort.abort();
      await task.catch(() => {});
      await notification.close();
      await usage.dispose();
      await attachments.dispose();
      await terminal.close();
    };
  },
};
