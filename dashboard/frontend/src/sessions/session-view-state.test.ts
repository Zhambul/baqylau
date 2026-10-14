import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { readEntryPage } from '../api/entries';
import { FakeEventSource } from '../api/fake-event-source.test-helper';
import { readHarnessCatalog, readHarnesses } from '../api/harnesses';
import { readSessionApplication } from '../api/session-application';
import { readSession } from '../api/session-data';
import { decodeSessionApplicationFrame } from '../api/stream-decoder';
import { translateEntry } from '../api/translators/entries';
import { translateSessionSnapshot } from '../api/translators/session-data';
import { AppState } from '../app/app-state.svelte';
import { requestId, sessionId } from '../app/domain-ids';
import type { Entry } from '../entries/model';
import { wireEntry, wireSession, wireSnapshot } from '../test/session-fixture';
import { SessionViewState } from './session-view-state.svelte';

vi.mock('../api/entries', () => ({ readEntryPage: vi.fn() }));
vi.mock('../api/harnesses', () => ({
  readHarnesses: vi.fn(),
  readHarnessCatalog: vi.fn(),
}));
vi.mock('../api/session-application', () => ({
  readSessionApplication: vi.fn(),
}));
vi.mock('../api/session-data', () => ({ readSession: vi.fn() }));

const FEED_BOUND = 3000;

function wireApplication(queue: unknown): string {
  return JSON.stringify({
    preferences: {
      view_mode: 'default',
      notifications_muted: false,
      tasks_hidden: false,
      goal_hidden: false,
    },
    composer: { draft: null, queue },
    dialog: { draft: null },
    terminal: { window_id: '1', input_state: null },
    errors: [],
  });
}

function entries(newest: number, count: number): readonly Entry[] {
  return Array.from({ length: count }, (_, index) =>
    translateEntry(wireEntry(newest - index)),
  );
}

function prompt(cursor: number, text: string): Entry {
  const wire = wireEntry(cursor);
  return translateEntry({
    ...wire,
    body: {
      message_id: `message-${String(cursor)}`,
      role: 'user',
      phase: 'prompt',
      content: { text, media_type: 'text/plain' },
      recipient_actor_id: null,
      reply_to: null,
    },
  });
}

function sessionFrame(state: 'running' | 'finished'): MessageEvent {
  return new MessageEvent('sessionData', {
    data: JSON.stringify({
      session: { ...wireSession(), state },
      actors: [],
      entries: [],
    }),
    lastEventId: '60',
  });
}

function sessionView(): SessionViewState {
  return new SessionViewState(
    sessionId('session-one'),
    undefined,
    new AppState('#/'),
  );
}

/** Initialize a view and return its open stream. */
async function connectedView(): Promise<[SessionViewState, FakeEventSource]> {
  const opened: FakeEventSource[] = [];
  class OpenedSource extends FakeEventSource {
    constructor(url: string) {
      super(url);
      opened.push(this);
    }
  }
  vi.stubGlobal('EventSource', OpenedSource);
  const view = sessionView();
  await view.initialize(new AbortController().signal);
  const source = opened.at(-1);
  if (source === undefined) throw new Error('The view opened no stream.');
  return [view, source];
}

describe('session view state', () => {
  beforeEach(() => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot(wireSnapshot()),
    );
    vi.mocked(readEntryPage).mockResolvedValue({
      items: [],
      oldestCursor: 0,
      hasMore: false,
    });
    vi.mocked(readSessionApplication).mockResolvedValue(
      decodeSessionApplicationFrame(wireApplication(null)),
    );
    vi.mocked(readHarnesses).mockResolvedValue([]);
    vi.mocked(readHarnessCatalog).mockRejectedValue(new Error('no catalog'));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });

  it('keeps older rows that the user asks for in a full feed', async () => {
    const view = sessionView();
    view.entries = entries(8000, FEED_BOUND);
    view.oldestCursor = 5001;
    vi.mocked(readEntryPage).mockImplementation((_session, request) => {
      const before = request.before ?? 0;
      return Promise.resolve({
        items: [...entries(before - 1, request.limit)].reverse(),
        oldestCursor: before - request.limit,
        hasMore: true,
      });
    });

    await view.loadOlder();

    expect(view.entries.at(-1)?.cursor).toBe(view.oldestCursor);
    expect(view.entries.length).toBeGreaterThan(FEED_BOUND);
  });

  it('can read again the rows that live rows push out of a full feed', async () => {
    let initial: readonly Entry[] = entries(8000, FEED_BOUND);
    vi.mocked(readEntryPage).mockImplementation(() =>
      Promise.resolve({
        items: [...initial].reverse(),
        oldestCursor: 5001,
        hasMore: true,
      }),
    );
    const [view, source] = await connectedView();
    initial = [];
    source.dispatchEvent(
      new MessageEvent('sessionData', {
        data: JSON.stringify({
          session: null,
          actors: [],
          entries: [8001, 8002].map((cursor) => wireEntry(cursor)),
        }),
        lastEventId: '50',
      }),
    );

    expect(view.entries).toHaveLength(FEED_BOUND);
    expect(view.entries.at(-1)?.cursor).toBe(5003);
    expect(view.oldestCursor).toBe(5003);
  });

  it('shows a queue change that the session stream sends', async () => {
    const [view, source] = await connectedView();
    source.dispatchEvent(
      new MessageEvent('application', {
        data: wireApplication({
          items: [
            { request_id: 'request-one', text: 'queued in the terminal' },
          ],
          origin: 'harness',
        }),
      }),
    );

    expect(view.queuedPromptTexts).toEqual(['queued in the terminal']);
  });

  it('removes one of two equal queued prompts for each live delivery', async () => {
    const [view, source] = await connectedView();
    view.queuePendingPrompt(requestId('request-one'), 'same');
    view.queuePendingPrompt(requestId('request-two'), 'same');
    const delivered = wireEntry(43);
    source.dispatchEvent(
      new MessageEvent('sessionData', {
        data: JSON.stringify({
          session: null,
          actors: [],
          entries: [
            {
              ...delivered,
              body: {
                ...delivered.body,
                role: 'user',
                phase: 'prompt',
                content: { text: '@/tmp/file same', media_type: 'text/plain' },
              },
            },
          ],
        }),
        lastEventId: '50',
      }),
    );

    expect(view.queuedPromptTexts).toEqual(['same']);
  });

  it('shows a queued prompt that an older prompt ends with', () => {
    const view = sessionView();
    view.entries = [prompt(2, 'please continue'), prompt(1, 'fix the tests')];
    view.queuePendingPrompt(requestId('request-one'), 'continue');

    expect(view.queuedPromptTexts).toEqual(['continue']);
  });

  it('stops being live when the session finishes', async () => {
    const [view, source] = await connectedView();
    source.dispatchEvent(sessionFrame('finished'));

    expect(view.live).toBe(false);
  });

  it('becomes live when the composer resumes the parked session', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({
        ...wireSnapshot(),
        session: { ...wireSession(), state: 'finished' },
        live: false,
      }),
    );
    const [view, source] = await connectedView();
    source.dispatchEvent(sessionFrame('running'));

    expect(view.live).toBe(true);
  });

  it('keeps the live value of a session that stays running', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({ ...wireSnapshot(), live: false }),
    );
    const [view, source] = await connectedView();
    source.dispatchEvent(sessionFrame('running'));

    expect(view.live).toBe(false);
  });
});
