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
        theme: 'light',
        theme_revision: 3,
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

  it('starts each harness in the first bar column without a divider', () => {
    const application = limitedApplication(Date.now() / 1_000 + 60);
    const [claude] = application.usageRows;
    if (!claude) throw new Error('Missing Claude usage');
    const grok = {
      ...claude,
      harness: 'grok',
      displayName: 'Grok',
      limit: null,
      windows: ['Grok Models', 'Other Models'].map((label) => ({
        key: label,
        label,
        usedPercent: '20',
        resetsAt: null,
        durationMinutes: 43_200,
        scope: 'model' as const,
        modelId: label,
      })),
    };
    appState.application = { ...application, usageRows: [claude, grok] };
    const { container } = render(AccountUsageStrip);
    const bars = container.querySelectorAll<HTMLElement>('.ubar');
    expect(Array.from(bars, (bar) => bar.style.gridColumn)).toEqual([
      '2',
      '2',
      '3',
    ]);
    expect(bars[1]).not.toHaveClass('usep');
    expect(bars[2]).toHaveClass('usep');
  });

  it('hides usage until the harness is enabled again', async () => {
    appState.application = limitedApplication(Date.now() / 1_000 + 60);
    const { container } = render(AccountUsageStrip);
    void appState.setHarnessEnabled('claude_code', false);
    await tick();
    expect(container.querySelector('.ureset')).toBeNull();
    void appState.setHarnessEnabled('claude_code', true);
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
