// Copyright (c) 2026 Zhambyl Yermagambet
// Keep terminal attachment separate from the shared server process.
import { randomUUID } from "node:crypto";
import { terminalContract } from "./terminal_contract.mjs";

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
    if (terminals.get(sessionID)?.key === key) terminals.delete(sessionID);
    if (left === undefined) return;
    const detached = record(await context.session.get({ sessionID }), "baqylau.terminal.detached", left.run);
    await save(detached);
    notification.send(detached, left);
  };
  const registration = await context.rpc.register(terminalContract, {
    attach: async (terminal) => {
      const session = await context.session.get({ sessionID: terminal.sessionID });
      if (session.parentID || session.location.directory !== context.location.directory) return {};
      const key = `${terminal.windowID}:${terminal.processID}`;
      const left = shown.get(key);
      if (left !== undefined && left !== session.id) await detach(left, key);
      const sessionRuns = runs.get(session.id) ?? new Map();
      const run = sessionRuns.get(key)?.run ?? randomUUID();
      const attachedTerminal = { ...terminal, key, run };
      sessionRuns.set(key, attachedTerminal);
      runs.set(session.id, sessionRuns);
      shown.set(key, session.id);
      terminals.set(session.id, attachedTerminal);
      const attached = record(session, "baqylau.terminal.attached", run);
      await save(attached);
      notification.send(attached, terminal);
      return {};
    },
  });
  return {
    send(record) {
      const terminal = terminals.get(record.root_id);
      if (terminal) notification.send({ ...record, terminal_run: terminal.run }, terminal);
    },
    close: () => registration.dispose(),
  };
}
