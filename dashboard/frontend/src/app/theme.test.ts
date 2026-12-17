import { beforeEach, describe, expect, it, vi } from 'vitest';

import { readGlobalApplication, saveTheme } from '../api/application';
import { DashboardTheme } from './theme.svelte';

vi.mock('../api/application', () => ({
  readGlobalApplication: vi.fn(),
  saveTheme: vi.fn(),
}));

describe('dashboard theme', () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it('keeps a later change from another device when a save reply is late', async () => {
    const theme = new DashboardTheme();
    vi.mocked(saveTheme).mockResolvedValue({ theme: 'light', revision: 1 });
    const saving = theme.toggle();
    expect(theme.current).toBe('light');
    const repeated = theme.toggle();
    expect(saveTheme).toHaveBeenCalledOnce();
    theme.accept({ theme: 'dark', revision: 2 });
    await Promise.all([saving, repeated]);
    expect(theme.current).toBe('dark');
    expect(theme.busy).toBe(false);
  });

  it('keeps a confirmed stream change if the reply is lost', async () => {
    const theme = new DashboardTheme();
    vi.mocked(saveTheme).mockRejectedValue(new Error('lost reply'));
    vi.mocked(readGlobalApplication).mockRejectedValue(new Error('offline'));
    const saving = theme.toggle();
    theme.accept({ theme: 'light', revision: 1 });
    await saving;
    expect(theme.current).toBe('light');
    expect(readGlobalApplication).toHaveBeenCalledOnce();
  });
});
