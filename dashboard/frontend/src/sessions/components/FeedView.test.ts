import { flushSync } from 'svelte';
import { render } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';

import { decodeSessionApplicationFrame } from '../../api/stream-decoder';
import { translateHarness } from '../../api/translators/harnesses';
import { translateEntry } from '../../api/translators/entries';
import { AppState } from '../../app/app-state.svelte';
import { sessionId } from '../../app/domain-ids';
import type { ViewMode } from '../../application/session-model';
import * as markup from '../../entries/markup';
import { wireEntry } from '../../test/session-fixture';
import { SessionViewState } from '../session-view-state.svelte';
import FeedView from './FeedView.svelte';

vi.mock('../../entries/markup', async () => {
  const actual = await vi.importActual<typeof import('../../entries/markup')>(
    '../../entries/markup',
  );
  return { ...actual, markdownHtml: vi.fn(actual.markdownHtml) };
});

function applicationFrame(viewMode: ViewMode) {
  return decodeSessionApplicationFrame(
    JSON.stringify({
      preferences: {
        view_mode: viewMode,
        notifications_muted: false,
        tasks_hidden: false,
        goal_hidden: false,
      },
      composer: { draft: null, queue: null },
      dialog: { draft: null },
      terminal: { window_id: '1', input_state: null },
      errors: [],
    }),
  );
}

function message(cursor: number) {
  return translateEntry({
    ...wireEntry(cursor),
    body: {
      message_id: `message-${String(cursor)}`,
      role: 'assistant',
      phase: 'intermediate',
      content: {
        text: `## Step ${String(cursor)}\n\nI read \`api/server.py\`.`,
        media_type: 'text/markdown',
      },
      recipient_actor_id: null,
      reply_to: null,
    },
  });
}

describe('session feed', () => {
  it('shows the compacted context of a harness that writes it readably', () => {
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/'),
    );
    view.harness = translateHarness({
      name: 'claude_code',
      display_name: 'Claude Code',
      launchable: true,
      default_for_launch: true,
      supports_attachments: true,
      control_names: [],
      supports_accounts: false,
      supports_terminal_input: true,
      supports_readable_compaction_context: true,
      requires_initial_message: false,
    });
    // The verbose mode opens each item, so the page has the item body.
    view.application = applicationFrame('verbose');
    view.entries = [
      translateEntry({
        ...wireEntry(1),
        type: 'compaction_finished',
        body: {
          before_tokens: 100,
          after_tokens: 20,
          context: { text: 'Readable summary', media_type: 'text/markdown' },
        },
      }),
    ];

    const { container } = render(FeedView, { props: { view } });

    expect(container.innerHTML).toContain('Readable summary');
  });

  it('makes the markup of a new live row only', () => {
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/'),
    );
    view.application = applicationFrame('standard');
    view.entries = Array.from({ length: 50 }, (_, index) =>
      message(50 - index),
    );
    render(FeedView, { props: { view } });
    flushSync();
    const calls = vi.mocked(markup.markdownHtml);
    calls.mockClear();

    view.entries = [message(51), ...view.entries];
    flushSync();

    expect(calls).toHaveBeenCalledOnce();
  });
});
