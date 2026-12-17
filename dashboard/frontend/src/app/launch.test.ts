import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { launchSession } from '../api/new-session';
import { readSessionList } from '../api/session-data';
import { translateSessionSnapshot } from '../api/translators/session-data';
import type { LaunchResult } from '../new-session/model';
import { wireSnapshot } from '../test/session-fixture';
import { AppState } from './app-state.svelte';

vi.mock('../api/new-session', () => ({ launchSession: vi.fn() }));
vi.mock('../api/session-data', () => ({ readSessionList: vi.fn() }));

let app: AppState;
beforeEach(() => {
  vi.useFakeTimers();
  app = new AppState('#/');
  vi.spyOn(app.audit, 'record').mockReturnValue(undefined);
  vi.spyOn(app.badges, 'refresh').mockResolvedValue(undefined);
});
afterEach(() => {
  app.destroy();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

function start(prompt: string) {
  const request = {
    harness: 'claude-code',
    workingDirectory: '/work/project',
    initialText: prompt,
    modelId: '',
    effort: '',
    accountId: '',
    resumeSessionId: null,
    attachments: [],
  };
  return app.beginLaunch(
    request,
    {
      mode: 'new',
      toolLabel: 'Claude Code',
      model: '',
      effort: '',
      account: '',
      prompt,
    },
    { ...request, prompt },
  );
}

function snapshot(id: string, windowId: string) {
  return translateSessionSnapshot({ ...wireSnapshot(id), window_id: windowId });
}

function accepted(windowId: string): LaunchResult {
  return { status: 'started', windowId, reason: null };
}

it('opens immediately and matches a session that arrives before the launch reply', async () => {
  let accept!: (result: LaunchResult) => void;
  vi.mocked(launchSession).mockReturnValue(
    new Promise((resolve) => {
      accept = resolve;
    }),
  );
  const request = start('first prompt');
  const current = app.pendingLaunch;
  if (!current) throw new Error('No local launch');
  current.draft = 'follow up';
  expect(app.route).toEqual({ kind: 'launching', launchId: current.id });
  expect(app.sessions).toHaveLength(0);
  vi.mocked(readSessionList).mockResolvedValue({
    cursor: 9,
    sessions: [snapshot('manual', '8'), snapshot('correct', '7')],
  });
  await app.loadSessions();
  expect(app.pendingLaunch).toBe(current);
  accept(accepted('7'));
  await request;
  expect(app.route).toMatchObject({ kind: 'session', sessionId: 'correct' });
  expect(app.launches.size).toBe(0);
  expect([...app.launchDrafts.values()]).toEqual([
    { draft: 'follow up', prompt: 'first prompt' },
  ]);
  expect(launchSession).toHaveBeenCalledOnce();
  expect(app.sessions).toHaveLength(2);
});

it('matches simultaneous launches in one directory and leaves the current page open', async () => {
  vi.mocked(launchSession)
    .mockResolvedValueOnce(accepted('7'))
    .mockResolvedValueOnce(accepted('9'));
  await start('one');
  await start('two');
  expect(app.launches.size).toBe(2);
  const manual = snapshot('manual', '8');
  const second = snapshot('second', '9');
  vi.mocked(readSessionList).mockResolvedValue({
    cursor: 9,
    sessions: [manual, second],
  });
  await app.loadSessions();
  expect(app.route).toMatchObject({ kind: 'session', sessionId: 'second' });
  expect([...app.launches.values()].map((item) => item.display.prompt)).toEqual(
    ['one'],
  );
  app.navigate({ kind: 'list' });
  vi.mocked(readSessionList).mockResolvedValue({
    cursor: 10,
    sessions: [manual, second, snapshot('first', '7')],
  });
  await app.loadSessions();
  expect(app.route).toEqual({ kind: 'list' });
  expect(app.sessions).toHaveLength(3);
  expect(app.launches.size).toBe(0);
});

it('keeps a failed launch for retry without taking over a later launch', async () => {
  vi.mocked(launchSession).mockResolvedValue(accepted('7'));
  await start('one');
  const first = app.pendingLaunch;
  await vi.advanceTimersByTimeAsync(60_000);
  await start('two');
  await vi.advanceTimersByTimeAsync(60_000);
  expect(first?.failure).toContain('Check the terminal');
  expect(app.pendingLaunch?.failure).toBeNull();
  expect(app.pendingLaunch?.display.prompt).toBe('two');
  expect(launchSession).toHaveBeenCalledTimes(2);
});
