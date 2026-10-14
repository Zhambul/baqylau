// Copyright (c) 2026 Zhambyl Yermagambet
// Keep terminal attachment separate from the shared server process.
import { randomUUID } from "node:crypto";
import { terminalContract } from "./terminal_contract.mjs";

const EXECUTION_ENDS = ["session.execution.succeeded", "session.execution.failed", "session.execution.interrupted"];

export async function registerTerminal(context, save, notification) {
  // The terminal that sends the hooks of each root session, with its run.
  const terminals = new Map();
  // The root session that each terminal shows now.
  const shown = new Map();
  // The terminals that show each root session, with their runs. One run is
  // one time that a terminal shows the session. One terminal process can show
  // another session and then this session again, so its process does not
  // name the run.
  const runs = new Map();
  // The root sessions that run a turn now.
  const running = new Set();
  // A session in a tab that the terminal does not show goes on with its turn.
  // These are the terminals that left each such session. They end their runs
  // at the end of the turn.
  const hidden = new Map();
  // The session of each last attachment. A deleted session has no native row,
  // so its last record uses this copy.
  const attachedSessions = new Map();
  const record = (session, type, run) => ({
    event: {
      id: `baqylau:${randomUUID()}`,
      type,
      created: Date.now(),
      data: { sessionID: session.id },
    },
    session,
    root_id: session.id,
    terminal_run: run,
  });
  // A terminal that shows another session ends its run of this session. Baqylau
  // then ends the session, so each other terminal that still shows it starts a
  // new run at its next attachment.
  const detach = async (sessionID, key) => {
    const left = runs.get(sessionID)?.get(key);
    runs.delete(sessionID);
    hidden.delete(sessionID);
    if (terminals.get(sessionID)?.key === key) terminals.delete(sessionID);
    if (left === undefined) return;
    const session = await context.session.get({ sessionID }).catch(() => attachedSessions.get(sessionID));
    const detached = record(session, "baqylau.terminal.detached", left.run);
    await save(detached);
    notification.send(detached, left);
  };
  const leave = async (sessionID, key) => {
    if (!running.has(sessionID)) return detach(sessionID, key);
    hidden.set(sessionID, new Set([...(hidden.get(sessionID) ?? []), key]));
  };
  const registration = await context.rpc.register(terminalContract, {
    attach: async (terminal) => {
      const session = await context.session.get({ sessionID: terminal.sessionID });
      if (session.parentID || session.location.directory !== context.location.directory) return {};
      const key = `${terminal.windowID}:${terminal.processID}`;
      const left = shown.get(key);
      // The terminal shows the new session also when the end of the old run fails.
      shown.set(key, session.id);
      if (left !== undefined && left !== session.id) await leave(left, key);
      hidden.get(session.id)?.delete(key);
      attachedSessions.set(session.id, session);
      const sessionRuns = runs.get(session.id) ?? new Map();
      const run = sessionRuns.get(key)?.run ?? randomUUID();
      const attachedTerminal = { ...terminal, key, run };
      sessionRuns.set(key, attachedTerminal);
      runs.set(session.id, sessionRuns);
      terminals.set(session.id, attachedTerminal);
      const attached = record(session, "baqylau.terminal.attached", run);
      await save(attached);
      notification.send(attached, terminal);
      return {};
    },
  });
  return {
    // Send the start or the end of a root session's turn as a hook of its terminal.
    async send(record) {
      const sessionID = record.root_id;
      const ended = EXECUTION_ENDS.includes(record.event.type);
      if (!ended) running.add(sessionID);
      const terminal = terminals.get(sessionID);
      if (terminal) notification.send({ ...record, terminal_run: terminal.run }, terminal);
      if (!ended) return;
      running.delete(sessionID);
      for (const key of [...(hidden.get(sessionID) ?? [])]) await detach(sessionID, key);
    },
    close: () => registration.dispose(),
  };
}
