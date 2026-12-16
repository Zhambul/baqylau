import { StreamRecovery } from '../shared/browser/stream-recovery';
import { liveSource, type LiveSource } from './live-source';

/**
 * One change stream for each extension and scope, which every view of that
 * extension and scope shares. A page can mount one view for each feed row, and
 * a stream for each view took one connection each and woke every view once for
 * each stream.
 */
type SharedStream = {
  source: LiveSource;
  readonly recovery: StreamRecovery;
  readonly listeners: Set<() => void>;
};

const streams = new Map<string, SharedStream>();

function notify(stream: SharedStream): void {
  for (const listener of [...stream.listeners]) listener();
}

function opened(url: string, owner: string, scope: unknown): SharedStream {
  const found = streams.get(url);
  if (found !== undefined) return found;
  const open = (): LiveSource => {
    const source = liveSource(url, {
      kind: 'extension',
      extension_id: owner,
      scope,
    });
    source.onopen = () => {
      stream.recovery.opened();
    };
    source.onerror = () => {
      source.close();
      stream.recovery.disconnected();
    };
    source.addEventListener('changes', () => {
      notify(stream);
    });
    source.addEventListener('reset', () => {
      notify(stream);
    });
    return source;
  };
  const stream: SharedStream = {
    source: open(),
    recovery: new StreamRecovery(() => {
      stream.source = open();
    }),
    listeners: new Set(),
  };
  streams.set(url, stream);
  return stream;
}

/**
 * Follow one extension's record changes in one scope. The open stream holds
 * the scope on the host, so the scope's sources stay active while a view
 * watches it. The watch connects again after a drop. The stream
 * closes when the last view that watches it stops.
 */
export function watchExtensionChanges(
  owner: string,
  scope: unknown,
  listener: () => void,
  signal: AbortSignal,
): () => void {
  const path = `/api/extensions/${encodeURIComponent(owner)}/changes`;
  const url = `${path}?scope=${encodeURIComponent(JSON.stringify(scope))}`;
  const stream = opened(url, owner, scope);
  // A watch of its own, so that one view that watches twice stops each watch alone.
  const watch = (): void => {
    listener();
  };
  stream.listeners.add(watch);
  const stop = (): void => {
    signal.removeEventListener('abort', stop);
    if (!stream.listeners.delete(watch) || stream.listeners.size > 0) return;
    stream.recovery.destroy();
    stream.source.close();
    streams.delete(url);
  };
  signal.addEventListener('abort', stop);
  return stop;
}
