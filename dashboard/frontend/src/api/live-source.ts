import { createParser, type EventSourceMessage } from 'eventsource-parser';

type Position = { cursor: number; view_revision: number | null };
type Watch =
  | ({ kind: 'global' } & Position)
  | ({
      kind: 'session';
      session_id: string;
      after_entry?: number | null;
      reset_on_backlog?: boolean;
    } & Position)
  | { kind: 'extension'; extension_id: string; scope: unknown };

export type LiveSource = EventTarget & {
  onopen: ((event: Event) => unknown) | null;
  onerror: ((event: Event) => unknown) | null;
  close(): void;
};

// A tab shares one socket. Closing a view removes its ID before the next
// subscription starts. In-flight frames from the old view cannot reach it.
let socket: WebSocket | null = null;
let sequence = 0;
let useHttp = false;
const readers = new Map<number, SocketSource>();

export function socketAvailable(): boolean {
  return !useHttp && typeof WebSocket !== 'undefined';
}

function connect(): void {
  if (socket !== null) return;
  const url = new URL('/api/live', location.href);
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const connection = new WebSocket(url);
  socket = connection;
  let opened = false;
  connection.onopen = () => {
    if (socket !== connection) return;
    opened = true;
    for (const reader of readers.values()) reader.subscribe();
  };
  connection.onmessage = (event: MessageEvent<unknown>) => {
    if (socket !== connection || typeof event.data !== 'string') return;
    const split = event.data.indexOf('\n');
    if (split < 1) return;
    const id = Number(event.data.slice(0, split));
    readers.get(id)?.parser.feed(event.data.slice(split + 1));
  };
  connection.onclose = () => {
    if (socket !== connection) return;
    socket = null;
    // A proxy or a server from an earlier release can refuse the upgrade.
    if (!opened) useHttp = true;
    for (const reader of [...readers.values()]) reader.disconnected();
  };
}

class SocketSource extends EventTarget implements LiveSource {
  readonly id = ++sequence;
  onopen: LiveSource['onopen'] = null;
  onerror: LiveSource['onerror'] = null;
  readonly parser = createParser({
    onEvent: (event: EventSourceMessage) => {
      if (event.event === 'error') {
        this.disconnected();
        return;
      }
      this.dispatchEvent(
        new MessageEvent(event.event ?? 'message', {
          data: event.data,
          lastEventId: event.id ?? '',
        }),
      );
    },
  });

  constructor(private readonly watch: Watch) {
    super();
    connect();
    readers.set(this.id, this);
    if (socket?.readyState === WebSocket.OPEN)
      queueMicrotask(() => {
        this.subscribe();
      });
  }

  subscribe(): void {
    if (!readers.has(this.id) || socket?.readyState !== WebSocket.OPEN) return;
    socket.send(JSON.stringify({ id: this.id, ...this.watch }));
    this.onopen?.(new Event('open'));
  }

  disconnected(): void {
    if (!readers.has(this.id)) return;
    this.close();
    this.onerror?.(new Event('error'));
  }

  close(): void {
    if (!readers.delete(this.id)) return;
    if (socket?.readyState === WebSocket.OPEN)
      socket.send(JSON.stringify({ kind: 'close', id: this.id }));
    // Keep the connection when a view is replaced in the same turn.
    queueMicrotask(() => {
      if (readers.size !== 0) return;
      const idle = socket;
      socket = null;
      idle?.close();
    });
  }
}

export function liveSource(url: string, watch: Watch): LiveSource {
  return socketAvailable() ? new SocketSource(watch) : new EventSource(url);
}
