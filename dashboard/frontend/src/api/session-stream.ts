import { liveSource, type LiveSource } from './live-source';
import { eventCursor, messageText } from './stream-message';
import type { SessionId } from '../app/domain-ids';
import type { SessionApplication } from '../application/session-model';
import {
  decodeSessionApplicationFrame,
  decodeSessionStreamFrame,
  decodeViewReset,
} from './stream-decoder';
import type { SessionStreamDelta } from './stream-decoder';

export type SessionStreamCallbacks = {
  readonly opened: () => void;
  readonly disconnected: () => void;
  readonly delta: (frame: SessionStreamDelta, cursor: number) => void;
  readonly application: (application: SessionApplication) => void;
  /** The server closes the stream after this; the client reloads its view. */
  readonly reset: (viewRevision: number, reason: 'reset' | 'backlog') => void;
  readonly invalid: (error: Error) => void;
};

export class SessionStream {
  readonly source: LiveSource;

  constructor(
    sessionId: SessionId,
    position: {
      readonly cursor: number;
      readonly viewRevision: number | null;
      /** The highest entry row that the view has; a projection commits some entries late. */
      readonly entryCursor?: number | null;
      readonly resetOnBacklog?: boolean;
    },
    callbacks: SessionStreamCallbacks,
    factory: typeof liveSource = liveSource,
  ) {
    const view =
      position.viewRevision === null
        ? ''
        : `&view_revision=${encodeURIComponent(String(position.viewRevision))}`;
    const entries =
      position.entryCursor === undefined || position.entryCursor === null
        ? ''
        : `&after_entry=${encodeURIComponent(String(position.entryCursor))}`;
    const refresh = position.resetOnBacklog ? '&reset_on_backlog=true' : '';
    this.source = factory(
      `/sessionData/${encodeURIComponent(sessionId)}/stream?after_cursor=${encodeURIComponent(String(position.cursor))}${view}${entries}${refresh}`,
      {
        kind: 'session',
        cursor: position.cursor,
        view_revision: position.viewRevision,
        session_id: sessionId,
        after_entry: position.entryCursor ?? null,
        ...(position.resetOnBacklog ? { reset_on_backlog: true } : {}),
      },
    );
    this.source.onopen = callbacks.opened;
    // A reconnect of the browser keeps the first URL and its old entry row.
    // So the stream closes, and the view connects again from its position.
    this.source.onerror = () => {
      this.source.close();
      callbacks.disconnected();
    };
    this.source.addEventListener('sessionData', (event) => {
      try {
        callbacks.delta(
          decodeSessionStreamFrame(messageText(event)),
          eventCursor(event),
        );
      } catch (error) {
        callbacks.invalid(
          error instanceof Error ? error : new Error(String(error)),
        );
      }
    });
    for (const reason of ['reset', 'backlog'] as const) {
      this.source.addEventListener(reason, (event) => {
        try {
          const viewRevision = decodeViewReset(messageText(event));
          this.source.close();
          callbacks.reset(viewRevision, reason);
        } catch (error) {
          callbacks.invalid(
            error instanceof Error ? error : new Error(String(error)),
          );
        }
      });
    }
    this.source.addEventListener('application', (event) => {
      try {
        callbacks.application(
          decodeSessionApplicationFrame(messageText(event)),
        );
      } catch (error) {
        callbacks.invalid(
          error instanceof Error ? error : new Error(String(error)),
        );
      }
    });
  }

  close(): void {
    this.source.close();
  }
}
