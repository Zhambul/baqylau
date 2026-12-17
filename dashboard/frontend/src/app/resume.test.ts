import { expect, it, vi } from 'vitest';

import { launchSession } from '../api/new-session';
import { readSession } from '../api/session-data';
import { translateSessionSnapshot } from '../api/translators/session-data';
import { wireSnapshot } from '../test/session-fixture';
import { AppState } from './app-state.svelte';

vi.mock('../api/new-session', () => ({ launchSession: vi.fn() }));
vi.mock('../api/session-data', () => ({ readSession: vi.fn() }));

it('checks the same session again when its terminal is late', async () => {
  vi.useFakeTimers();
  const app = new AppState('#/');
  const navigate = vi.spyOn(app, 'navigate');
  const record = vi.spyOn(app.audit, 'record').mockReturnValue(undefined);
  const snapshot = translateSessionSnapshot(wireSnapshot());
  const id = snapshot.session.sessionId;
  vi.mocked(launchSession).mockResolvedValue({
    status: 'started',
    windowId: '4',
    reason: null,
  });
  vi.mocked(readSession)
    .mockResolvedValueOnce({ ...snapshot, live: false })
    .mockResolvedValueOnce(snapshot);
  try {
    await app.beginLaunch(
      {
        harness: 'codex',
        workingDirectory: snapshot.session.workingDirectory,
        initialText: 'private prompt',
        modelId: null,
        effort: null,
        accountId: null,
        resumeSessionId: id,
        attachments: [],
      },
      {
        mode: 'resume',
        toolLabel: 'Codex',
        model: '',
        effort: '',
        account: '',
        prompt: '',
      },
      {
        workingDirectory: snapshot.session.workingDirectory,
        harness: 'codex',
        modelId: '',
        effort: '',
        accountId: '',
        prompt: 'private prompt',
        resumeSessionId: id,
        attachments: [],
      },
    );
    await Promise.resolve();
    expect(app.pendingLaunch).not.toBeNull();
    expect(readSession).toHaveBeenCalledWith(id, expect.any(AbortSignal));
    await vi.advanceTimersByTimeAsync(1000);
    expect(app.pendingLaunch).toBeNull();
    expect(navigate).toHaveBeenLastCalledWith(
      { kind: 'session', sessionId: id, tab: 'mirror' },
      true,
    );
    await vi.advanceTimersByTimeAsync(120000);
    expect(readSession).toHaveBeenCalledTimes(2);
    expect(launchSession).toHaveBeenCalledOnce();
    expect(JSON.stringify(record.mock.calls)).not.toContain('private prompt');
    expect(app.launches.size).toBe(0);
  } finally {
    app.destroy();
    vi.useRealTimers();
  }
});
