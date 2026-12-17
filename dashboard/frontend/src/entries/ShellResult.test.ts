import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { translateEntryPage } from '../api/translators/entries';
import { foldShellEntries } from '../sessions/shell-fold';
import { wireEntry } from '../test/session-fixture';
import FeedItem from './FeedItem.svelte';
import { presentShell } from './presentation';

function command(read: () => Promise<string>): void {
  const page = translateEntryPage(
    {
      items: [
        {
          ...wireEntry(1),
          type: 'shell_started',
          body: {
            shell_id: 'shell',
            command: { text: 'run tests', media_type: 'text/plain' },
            execution: 'background',
          },
        },
        {
          ...wireEntry(2),
          type: 'shell_finished',
          body: {
            shell_id: 'shell',
            state: 'succeeded',
            exit_code: 0,
            result: null,
            deferred_result_lines: 2,
          },
        },
      ],
      oldest_cursor: 1,
      has_more: false,
    },
    read,
  );
  const [shell] = foldShellEntries([...page.items].reverse(), []);
  if (shell === undefined) throw new Error('Missing command');
  expect(shell.deferredResult?.lines).toBe(2);
  render(FeedItem, {
    presentation: presentShell(shell),
    extraClass: '',
    defaultOpen: false,
    rewindModes: [],
    rewindOpen: false,
    onOpenRewind: undefined,
    onCancelRewind: undefined,
    onRewind: undefined,
  });
}

describe('command output', () => {
  it('loads on first use and shares the result with copy and later opens', async () => {
    const user = userEvent.setup();
    const read = vi.fn().mockResolvedValue('one\ntwo');
    command(read);
    expect(read).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: '⧉copy' }));
    await waitFor(async () => {
      expect(await navigator.clipboard.readText()).toBe('one\ntwo');
    });
    await user.click(screen.getByText('run tests'));
    expect(screen.queryByText('one two')).toBeNull();
    await user.click(screen.getByText('run tests'));
    expect(await screen.findByText('one two')).toBeVisible();
    expect(read).toHaveBeenCalledExactlyOnceWith('entry-2');
  });

  it('allows a retry after a failed output request', async () => {
    const user = userEvent.setup();
    const read = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue('retried');
    command(read);
    await user.click(screen.getByText('run tests'));
    await user.click(await screen.findByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('retried')).toBeVisible();
    expect(read).toHaveBeenCalledTimes(2);
  });
});
