import { render } from '@testing-library/svelte';
import { tick } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { decodeGlobalApplicationFrame } from '../../api/stream-decoder';
import { AppState } from '../../app/app-state.svelte';
import AccountUsageStrip from './AccountUsageStrip.svelte';

const appState = new AppState('#/');

vi.mock('../../app/app-context', () => ({ getAppState: () => appState }));

/** A Claude row at its five-hour limit, with one reset time. */
function limitedApplication(resetsAt: number) {
  return decodeGlobalApplicationFrame(
    JSON.stringify({
      usage_rows: [
        {
          harness: 'claude_code',
          account_id: null,
          display_name: 'claude',
          switchable: false,
          default_for_launch: true,
          plan: null,
          windows: [
            {
              key: 'five_hour',
              label: '5h',
              used_percent: '100',
              resets_at: resetsAt,
              duration_minutes: 300,
              scope: 'account',
              model_id: null,
            },
          ],
          scheduling_score: null,
          scheduling_allowed: false,
          limit: { model_id: null, message: null, resets_at: resetsAt },
          authentication_error: null,
          collection_error: null,
        },
      ],
      notifications: { enabled: true, latest: null },
      preferences: {
        new_session: {
          working_directory: null,
          harness: null,
          model: null,
          effort: null,
        },
        new_session_drafts: [],
        hidden_harnesses: [],
        hidden_directories: {},
        limits: {
          upload_bytes: 1_000,
          rename_characters: 80,
          presence_seconds: 30,
        },
      },
    }),
  );
}

describe('account usage strip', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('hides usage until the harness is enabled again', async () => {
    appState.application = limitedApplication(Date.now() / 1_000 + 60);
    const { container } = render(AccountUsageStrip);
    appState.setHarnessEnabled('claude_code', false);
    await tick();
    expect(container.querySelector('.ureset')).toBeNull();
    appState.setHarnessEnabled('claude_code', true);
    await tick();
    expect(container.querySelector('.ureset')).toBeVisible();
  });

  it('counts down to the reset while the page stays open', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-10-15T12:00:00Z'));
    appState.application = limitedApplication(
      Date.now() / 1_000 + 2 * 3_600 + 30,
    );
    const { container } = render(AccountUsageStrip);
    const resets = (): string[] =>
      Array.from(container.querySelectorAll('.ureset'), (node) =>
        node.textContent.replace(/\s+/g, ' ').trim(),
      );
    expect(resets()).toEqual(['resets in 2h 0m', 'resets in 2h 0m']);

    await vi.advanceTimersByTimeAsync(60 * 60 * 1_000);
    expect(resets()).toEqual(['resets in 1h 0m', 'resets in 1h 0m']);

    await vi.advanceTimersByTimeAsync(2 * 60 * 60 * 1_000);
    expect(resets()).toEqual(['resets now', 'resets now']);
  });
});
