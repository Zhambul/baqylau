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
import { actorId, requestId, sessionId } from '../app/domain-ids';
import type { Entry } from '../entries/model';
import {
  wireActor,
  wireEntry,
  wireSession,
  wireSnapshot,
} from '../test/session-fixture';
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
vi.mock('../api/browser-telemetry', () => ({
  recordOptimisticAction: vi.fn(() => Promise.resolve()),
  recordClientFailure: vi.fn(() => Promise.resolve()),
}));

const FEED_BOUND = 3000;

function wireApplication(queue: unknown, dialogDraft: unknown = null): string {
  return JSON.stringify({
    preferences: {
      view_mode: 'focus',
      notifications_muted: false,
      tasks_hidden: false,
      goal_hidden: false,
    },
    composer: { draft: null, queue },
    dialog: { draft: dialogDraft },
    terminal: { window_id: '1', input_state: null },
    errors: [],
  });
}

function entries(newest: number, count: number): readonly Entry[] {
  return Array.from({ length: count }, (_, index) =>
    translateEntry(wireEntry(newest - index)),
  );
}

function jobRow(cursor: number) {
  const envelope = wireEntry(cursor);
  if (cursor === 100)
    return {
      ...envelope,
      type: 'shell_started' as const,
      body: {
        shell_id: 'shell-job',
        command: { text: 'npm run build', media_type: 'text/plain' },
        execution: 'background' as const,
      },
    };
  return {
    ...envelope,
    type: 'shell_output' as const,
    body: {
      shell_id: 'shell-job',
      stream: 'output' as const,
      mode: 'append' as const,
      content: { text: `line ${String(cursor)}\n`, media_type: 'text/plain' },
    },
  };
}

function wirePrompt(cursor: number, text: string) {
  return {
    ...wireEntry(cursor),
    body: {
      message_id: `message-${String(cursor)}`,
      role: 'user' as const,
      phase: 'prompt' as const,
      content: { text, media_type: 'text/plain' as const },
      recipient_actor_id: null,
      reply_to: null,
    },
  };
}

function prompt(cursor: number, text: string): Entry {
  return translateEntry(wirePrompt(cursor, text));
}

function liveRows(rows: readonly unknown[], cursor = 50): MessageEvent {
  return new MessageEvent('sessionData', {
    data: JSON.stringify({ session: null, actors: [], entries: rows }),
    lastEventId: String(cursor),
  });
}

function queueFrame(...requestIds: readonly string[]): MessageEvent {
  return new MessageEvent('application', {
    data: wireApplication(
      requestIds.length === 0
        ? null
        : {
            items: requestIds.map((id) => ({ request_id: id, text: 'fix it' })),
            origin: 'harness',
          },
    ),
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

function sessionView(actor?: string): SessionViewState {
  return new SessionViewState(
    sessionId('session-one'),
    actor === undefined ? undefined : actorId(actor),
    new AppState('#/'),
  );
}

/** Replace the browser EventSource, and return each source that the code opens. */
function openedSources(): FakeEventSource[] {
  const opened: FakeEventSource[] = [];
  class OpenedSource extends FakeEventSource {
    constructor(url: string) {
      super(url);
      opened.push(this);
    }
  }
  vi.stubGlobal('WebSocket', undefined);
  vi.stubGlobal('EventSource', OpenedSource);
  return opened;
}

function streamPosition(source: FakeEventSource | undefined): URLSearchParams {
  return new URL(source?.url ?? '', 'http://localhost').searchParams;
}

/** Initialize a view and return its open stream. */
async function connectedView(): Promise<[SessionViewState, FakeEventSource]> {
  const opened = openedSources();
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
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });

  it('reads one fresh page after a large gap and resumes after its last row', async () => {
    const opened = openedSources();
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/s/session-one'),
    );
    await view.initialize(new AbortController().signal);
    expect(streamPosition(opened[0]).has('reset_on_backlog')).toBe(false);
    view.pause();
    view.resume();
    expect(streamPosition(opened[1]).get('reset_on_backlog')).toBe('true');
    vi.mocked(readSession).mockResolvedValueOnce({
      ...translateSessionSnapshot({ ...wireSnapshot(), cursor: 500 }),
      firstPage: {
        items: [translateEntry(wireEntry(499))],
        oldestCursor: 499,
        hasMore: false,
        entryCursor: 800,
      },
    });
    opened[1]?.dispatchEvent(
      new MessageEvent('backlog', { data: '{"view_revision":3}' }),
    );
    await vi.waitFor(() => {
      expect(opened).toHaveLength(3);
    });
    const position = streamPosition(opened[2]);
    expect(position.get('after_cursor')).toBe('500');
    expect(position.get('after_entry')).toBe('800');
    expect(position.get('view_revision')).toBe('3');
    expect(position.has('reset_on_backlog')).toBe(false);
    expect(view.entries.map((entry) => entry.cursor)).toEqual([499]);
    view.destroy();
  });

  it('preserves older activity and unsent drafts on reconnect', async () => {
    const opened = openedSources();
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/s/session-one'),
    );
    await view.initialize(new AbortController().signal);
    vi.stubGlobal('scrollY', 300);
    view.pause();
    view.resume();
    expect(streamPosition(opened[1]).has('reset_on_backlog')).toBe(false);
    vi.stubGlobal('scrollY', 0);
    view.composerDraft = 'draft';
    view.pause();
    view.resume();
    expect(streamPosition(opened[2]).has('reset_on_backlog')).toBe(false);
    view.destroy();
  });

  it('keeps the replay when a prompt needs confirmation during reconnect', async () => {
    const opened = openedSources();
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/s/session-one'),
    );
    await view.initialize(new AbortController().signal);
    view.pause();
    view.resume();
    view.showPendingPrompt(requestId('one'), 'fix it');
    opened[1]?.dispatchEvent(
      new MessageEvent('backlog', { data: '{"view_revision":3}' }),
    );
    expect(readSession).toHaveBeenCalledOnce();
    expect(opened).toHaveLength(3);
    expect(streamPosition(opened[2]).has('reset_on_backlog')).toBe(false);
    opened[2]?.dispatchEvent(liveRows([wirePrompt(43, 'fix it')], 43));
    expect(view.pendingPrompts).toEqual([]);
    view.destroy();
  });

  it('requests the selected agent and starts the stream after all session rows', async () => {
    const opened = openedSources();
    const view = sessionView('actor-child');
    const signal = new AbortController().signal;
    vi.mocked(readSession).mockResolvedValue({
      ...translateSessionSnapshot(wireSnapshot()),
      firstPage: {
        items: [translateEntry(wireEntry(3, 'actor-child'))],
        oldestCursor: 3,
        hasMore: true,
        entryCursor: 900,
      },
    });
    await view.initialize(signal);
    expect(readSession).toHaveBeenCalledWith(
      view.sessionId,
      signal,
      40,
      'actor-child',
    );
    expect(streamPosition(opened[0]).get('after_entry')).toBe('900');
    await view.loadOlder();
    expect(vi.mocked(readEntryPage).mock.calls[0]?.[1]).toMatchObject({
      actorId: 'actor-child',
      before: 3,
    });
    view.destroy();
  });

  it('connects while the application and catalog are pending and keeps newer stream data', async () => {
    const initial = decodeSessionApplicationFrame(wireApplication(null));
    let finish: () => void = () => {
      throw new Error('No application request');
    };
    vi.mocked(readSessionApplication).mockReturnValueOnce(
      new Promise((resolve) => {
        finish = () => {
          resolve(initial);
        };
      }),
    );
    vi.mocked(readHarnessCatalog).mockReturnValueOnce(
      new Promise(() => undefined),
    );
    const [view, source] = await connectedView();
    expect(view.loadState).toBe('ready');
    expect(view.applicationState).toBe('loading');
    expect(view.catalogState).toBe('loading');
    source.dispatchEvent(liveRows([wireEntry(50)]));
    source.dispatchEvent(queueFrame('new'));
    finish();
    await Promise.resolve();
    expect(view.entries[0]?.cursor).toBe(50);
    expect(view.queuedPromptTexts).toEqual(['fix it']);
    view.destroy();
  });

  it('updates the header without rebuilding the feed until the actor name changes', async () => {
    const [view, source] = await connectedView();
    const updateActor = (name: string) =>
      source.dispatchEvent(
        new MessageEvent('sessionData', {
          data: JSON.stringify({
            session: null,
            actors: [{ ...wireActor(), name, status: 'executing' }],
            entries: [],
          }),
          lastEventId: '51',
        }),
      );
    source.dispatchEvent(liveRows([wireEntry(50)]));
    const items = view.feedItems;
    updateActor('lead');
    expect(view.cursor).toBe(51);
    expect(view.scopedActor?.status).toBe('executing');
    expect(view.feedItems).toBe(items);
    updateActor('reviewer');
    expect(view.feedItems[0]).toMatchObject({ label: 'reviewer' });
    view.destroy();
  });

  it('keeps older rows that the user asks for in a full feed', async () => {
    const view = sessionView();
    view.entries = entries(8000, FEED_BOUND);
    view.oldestCursor = 5001;
    // Focus mode shows one reply per prompt.
    expect(view.visibleFeedCount).toBe(1);
    vi.mocked(readEntryPage).mockResolvedValueOnce({
      items: Array.from({ length: 40 }, (_, index) =>
        prompt(4961 + index, 'Older prompt'),
      ),
      oldestCursor: 4961,
      hasMore: true,
    });

    await view.loadOlder();

    expect(view.entries.at(-1)?.cursor).toBe(view.oldestCursor);
    expect(view.entries.length).toBeGreaterThan(FEED_BOUND);
  });

  it('reads past the try limit until the feed of one agent shows a row', async () => {
    const view = new SessionViewState(
      sessionId('session-one'),
      actorId('actor-child'),
      new AppState('#/'),
    );
    view.oldestCursor = 9960;
    // Only the rows below 3000 belong to the agent: that is more than the
    // rows that the try limit reads in one call.
    vi.mocked(readEntryPage).mockImplementation((_session, request) => {
      const before = request.before ?? 0;
      const oldest = Math.max(0, before - request.limit);
      return Promise.resolve({
        items: Array.from({ length: before - oldest }, (_, index) => {
          const cursor = oldest + index;
          return translateEntry(
            wireEntry(cursor, cursor < 3000 ? 'actor-child' : 'actor-lead'),
          );
        }),
        oldestCursor: oldest,
        hasMore: oldest > 0,
      });
    });

    await view.loadOlder();

    expect(view.entries.length).toBeGreaterThan(0);
    expect(view.oldestCursor).not.toBeNull();
  });

  it('stops reading older pages when the view ends', async () => {
    const view = sessionView('actor-child');
    view.oldestCursor = 20_000;
    vi.mocked(readEntryPage).mockImplementation((_session, request) => {
      // The person leaves the view of the agent after the first page.
      view.destroy();
      const before = request.before ?? 0;
      // Only rows of the lead: the rows of the agent are far older.
      return Promise.resolve({
        items: [...entries(before - 1, request.limit)].reverse(),
        oldestCursor: before - request.limit,
        hasMore: before - request.limit > 0,
      });
    });

    await view.loadOlder();

    expect(readEntryPage).toHaveBeenCalledOnce();
    expect(vi.mocked(readEntryPage).mock.calls[0]?.[1].signal?.aborted).toBe(
      true,
    );
  });

  it('starts the stream after the highest row that the feed of one agent read', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({
        ...wireSnapshot(),
        cursor: 500,
        actors: [
          wireActor(),
          {
            ...wireActor('session-one', 'actor-child'),
            role: 'child',
            parent_actor_id: 'actor-lead',
          },
        ],
      }),
    );
    // The newest page: one old row of the agent, then 39 rows of the lead.
    vi.mocked(readEntryPage).mockResolvedValue({
      items: [
        translateEntry(wireEntry(10, 'actor-child')),
        ...[...entries(138, 39)].reverse(),
      ],
      oldestCursor: 10,
      hasMore: false,
    });
    const opened = openedSources();
    const view = sessionView('actor-child');
    await view.initialize(new AbortController().signal);
    const first = opened.at(-1);
    expect(streamPosition(first).get('after_entry')).toBe('138');

    // A live row of the lead, then a drop: the view connects again.
    vi.useFakeTimers();
    first?.dispatchEvent(liveRows([wireEntry(140)], 510));
    first?.onerror?.();
    vi.advanceTimersByTime(4_000);

    expect(opened).toHaveLength(2);
    expect(streamPosition(opened.at(-1)).get('after_cursor')).toBe('510');
    expect(streamPosition(opened.at(-1)).get('after_entry')).toBe('140');
  });

  it('keeps a running job when live rows push its start row out of the feed', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({
        ...wireSnapshot(),
        cursor: 3_099,
        actors: [
          {
            ...wireActor(),
            background: {
              running_shell_ids: ['shell-job'],
              monitor_count: 0,
              background_job_count: 1,
            },
          },
        ],
      }),
    );
    // The job starts at row 100, and 2,999 rows come after it: the feed is full.
    vi.mocked(readEntryPage).mockResolvedValue({
      items: [
        translateEntry(jobRow(100)),
        ...[...entries(3_099, FEED_BOUND - 1)].reverse(),
      ],
      oldestCursor: 100,
      hasMore: true,
    });
    const [view, source] = await connectedView();

    source.dispatchEvent(liveRows([jobRow(3_100)], 3_100));

    expect(view.entries.map((entry) => entry.cursor)).not.toContain(100);
    expect(view.jobs.map((job) => job.shellId)).toEqual(['shell-job']);
    expect(view.jobs[0]?.output).toContain('line 3100');
  });

  it('reads the start row of a running job that the first page does not have', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({
        ...wireSnapshot(),
        cursor: 200,
        actors: [
          {
            ...wireActor(),
            background: {
              running_shell_ids: ['shell-job'],
              monitor_count: 0,
              background_job_count: 1,
            },
          },
        ],
      }),
    );
    // The job starts at cursor 100, and each later row is its output.
    vi.mocked(readEntryPage).mockImplementation((_session, request) => {
      const before = request.before ?? 200;
      const oldest = Math.max(0, before - request.limit);
      const items = Array.from({ length: before - oldest }, (_, index) =>
        translateEntry(jobRow(oldest + index)),
      ).filter((entry) => entry.cursor >= 100);
      return Promise.resolve({
        items,
        oldestCursor: oldest,
        hasMore: oldest > 0,
      });
    });
    const view = sessionView();

    await view.initialize(new AbortController().signal);

    expect(view.jobs.map((job) => job.shellId)).toEqual(['shell-job']);
    expect(view.jobs[0]?.output).toContain('line 199');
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

  it('stops showing a queued prompt when the server queue gives it back', async () => {
    const [view, source] = await connectedView();
    view.queuePendingPrompt(requestId('request-one'), 'fix it');
    source.dispatchEvent(queueFrame('request-one'));
    expect(view.queuedPromptTexts).toEqual(['fix it']);

    // The harness gives the queued text back to its input, or it ends.
    source.dispatchEvent(queueFrame());

    expect(view.queuedPromptTexts).toEqual([]);
  });

  it('does not show a queued prompt that the server queue had before the send result', async () => {
    const [view, source] = await connectedView();
    source.dispatchEvent(queueFrame('request-one'));
    source.dispatchEvent(queueFrame());

    view.queuePendingPrompt(requestId('request-one'), 'fix it');

    expect(view.queuedPromptTexts).toEqual([]);
  });

  it('keeps the question draft that the session stream sends', async () => {
    const [view, source] = await connectedView();
    source.dispatchEvent(
      new MessageEvent('application', {
        data: wireApplication(null, {
          attention_id: 'attention-one',
          answers: [{ selected: ['SQLite'], other: '' }],
          origin: view.clientId,
        }),
      }),
    );

    expect(view.application?.dialog.draft?.answers).toEqual([
      { selected: ['SQLite'], other: '' },
    ]);
  });

  it('removes the launch prompt when its first page or stream shows the user message', async () => {
    const [view, source] = await connectedView();
    view.launchPrompt = 'first';
    source.dispatchEvent(liveRows([wirePrompt(50, 'first')]));
    expect(view.launchPrompt).toBe('');
    view.destroy();
    const next = sessionView();
    next.launchPrompt = 'second';
    vi.mocked(readEntryPage).mockResolvedValueOnce({
      items: [prompt(51, 'second')],
      hasMore: false,
      oldestCursor: 51,
    });
    await next.initialize(new AbortController().signal);
    expect(next.launchPrompt).toBe('');
    next.destroy();
  });

  it('settles each older pending prompt when a newer prompt is delivered', async () => {
    const [view, source] = await connectedView();
    // The session did not confirm the first send, and the harness lost it.
    view.showPendingPrompt(requestId('request-one'), 'run the tests');
    view.showPendingPrompt(requestId('request-two'), 'check the logs');

    source.dispatchEvent(liveRows([wirePrompt(50, 'check the logs')]));

    expect(view.pendingPrompts).toEqual([]);
  });

  it('settles only the oldest of two equal pending prompts for one delivery', async () => {
    const [view, source] = await connectedView();
    view.showPendingPrompt(requestId('request-one'), 'yes');
    view.showPendingPrompt(requestId('request-two'), 'yes');

    source.dispatchEvent(liveRows([wirePrompt(50, 'yes')]));

    expect(view.pendingPrompts.map((pending) => pending.requestId)).toEqual([
      requestId('request-two'),
    ]);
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

  it('reads the snapshot again after a failed read, and does not stream the whole session', async () => {
    vi.useFakeTimers();
    vi.mocked(readSession)
      .mockRejectedValueOnce(new Error('Failed to fetch'))
      .mockResolvedValue(
        translateSessionSnapshot({ ...wireSnapshot(), cursor: 500 }),
      );
    const opened = openedSources();
    const view = sessionView();

    await view.initialize(new AbortController().signal);

    // A stream without the snapshot cursor sends each entry of the session.
    expect(opened).toHaveLength(0);
    expect(view.loadState).toBe('failed');

    await vi.advanceTimersByTimeAsync(4_000);

    expect(readSession).toHaveBeenCalledTimes(2);
    expect(view.loadState).toBe('ready');
    expect(opened).toHaveLength(1);
    expect(streamPosition(opened[0]).get('after_cursor')).toBe('500');
    view.destroy();
  });

  it('shows a failed first page, and its retry reads the first page', async () => {
    vi.mocked(readSession).mockResolvedValue(
      translateSessionSnapshot({ ...wireSnapshot(), cursor: 500 }),
    );
    vi.mocked(readEntryPage)
      .mockRejectedValueOnce(new Error('Request failed: 503'))
      .mockResolvedValue({
        items: [...entries(139, 40)].reverse(),
        oldestCursor: 100,
        hasMore: true,
      });
    const opened = openedSources();
    const view = sessionView();
    await view.initialize(new AbortController().signal);

    // The feed shows this failure and its retry button.
    expect(view.olderFailure).toBe('Request failed: 503');
    expect(view.entries).toEqual([]);

    await view.loadOlder();

    expect(vi.mocked(readEntryPage).mock.calls[1]?.[1]).toMatchObject({
      at: 500,
    });
    expect(view.olderFailure).toBeNull();
    expect(view.entries.at(0)?.cursor).toBe(139);
    expect(view.oldestCursor).not.toBeNull();

    // A drop after the retry: the stream starts after the rows of the first page.
    vi.useFakeTimers();
    opened.at(-1)?.onerror?.();
    vi.advanceTimersByTime(4_000);

    expect(streamPosition(opened.at(-1)).get('after_entry')).toBe('139');
  });
});
