import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { FakeEventSource } from '../api/fake-event-source.test-helper';
import { readSession, readSessionList } from '../api/session-data';
import { readEntryPage } from '../api/entries';
import { readSessionApplication } from '../api/session-application';
import { readHarnessCatalog, readHarnesses } from '../api/harnesses';
import {
  closeSession,
  interrupt,
  renameSession,
  sendText,
} from '../api/controls';
import { decodeSessionApplicationFrame } from '../api/stream-decoder';
import { requestId } from './domain-ids';
import { translateSessionSnapshot } from '../api/translators/session-data';
import type { HarnessDescription } from '../harnesses/model';
import { wireActor, wireSession, wireSnapshot } from '../test/session-fixture';
import App from './App.svelte';

vi.mock('../api/session-data', () => ({
  readSessionList: vi.fn(),
  readSession: vi.fn(),
  readSessionDirectories: vi.fn(),
}));
vi.mock('../api/entries', () => ({ readEntryPage: vi.fn() }));
vi.mock('../api/session-application', () => ({
  readSessionApplication: vi.fn(),
}));
vi.mock('../api/harnesses', () => ({
  readHarnesses: vi.fn(),
  readHarnessCatalog: vi.fn(),
}));
vi.mock('../api/controls', async () => {
  const actual =
    await vi.importActual<typeof import('../api/controls')>('../api/controls');
  return {
    ...actual,
    closeSession: vi.fn(),
    sendText: vi.fn(),
    interrupt: vi.fn(),
    renameSession: vi.fn(),
  };
});

const sources: FakeEventSource[] = [];
class Source extends FakeEventSource {
  constructor(url: string) {
    super(url);
    sources.push(this);
  }
}

function snapshot(id: string, title: string) {
  return translateSessionSnapshot({
    ...wireSnapshot(id),
    session: { ...wireSession(id), title },
    actors: [{ ...wireActor(id), status: 'awaiting_response' }],
  });
}

const HARNESS: HarnessDescription = {
  name: 'claude-code',
  displayName: 'Claude Code',
  launchable: true,
  defaultForLaunch: true,
  supportsAttachments: true,
  supportsAccounts: false,
  supportsTerminalInput: true,
  supportsReadableCompactionContext: false,
  requiresInitialMessage: false,
  capabilities: {
    send: true,
    interrupt: true,
    background: true,
    close: true,
    rename: true,
    autoname: true,
    rewind: true,
    compact: true,
    model: true,
    effort: true,
    answer: true,
    plan: true,
  },
};

function application() {
  return decodeSessionApplicationFrame(
    JSON.stringify({
      preferences: {
        view_mode: 'focus',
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

async function openSession(id: string, title: string): Promise<void> {
  window.location.hash = `#/s/${id}`;
  window.dispatchEvent(new HashChangeEvent('hashchange'));
  await waitFor(() => {
    expect(document.querySelector('.shead .proj')?.textContent).toBe(title);
  });
}

describe('header actions after a session switch', () => {
  beforeEach(() => {
    sources.length = 0;
    vi.stubGlobal('WebSocket', undefined);
    vi.stubGlobal('EventSource', Source);
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => undefined)),
    );
    const sessions = [
      snapshot('session-a', 'Session A'),
      snapshot('session-b', 'Session B'),
    ];
    vi.mocked(readSessionList).mockResolvedValue({ cursor: 42, sessions });
    vi.mocked(readSession).mockImplementation((id) => {
      const found = sessions.find((s) => s.session.sessionId === id);
      return found === undefined
        ? Promise.reject(new Error(`unknown session ${id}`))
        : Promise.resolve(found);
    });
    vi.mocked(readEntryPage).mockResolvedValue({
      items: [],
      oldestCursor: 0,
      hasMore: false,
    });
    vi.mocked(readSessionApplication).mockImplementation(() =>
      Promise.resolve(application()),
    );
    vi.mocked(readHarnesses).mockResolvedValue([HARNESS]);
    vi.mocked(readHarnessCatalog).mockRejectedValue(new Error('no catalog'));
    vi.mocked(closeSession).mockResolvedValue({
      kind: 'basic',
      requestId: requestId('request-one'),
      status: 'acknowledged',
      reason: null,
    });
    vi.mocked(renameSession).mockResolvedValue({
      kind: 'basic',
      requestId: requestId('request-one'),
      status: 'acknowledged',
      reason: null,
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });

  async function connectedApp(): Promise<void> {
    window.location.hash = '#/s/session-a';
    render(App);
    await waitFor(() => {
      expect(sources.some((s) => s.url.startsWith('/sessionData/stream'))).toBe(
        true,
      );
    });
    for (const source of sources) source.onopen?.();
    await waitFor(() => {
      expect(document.querySelector('.shead .proj')?.textContent).toBe(
        'Session A',
      );
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '✕ close' })).toBeEnabled();
    });
  }

  it('lets the user type during a switch and reads history at the fresh cursor', async () => {
    await connectedApp();
    let finish: () => void = () => {
      throw new Error('No snapshot request');
    };
    vi.mocked(readSession).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = () => {
            resolve({ ...snapshot('session-b', 'Updated B'), cursor: 500 });
          };
        }),
    );
    await openSession('session-b', 'Session B');
    const input = screen.getByRole('textbox', { name: 'message' });
    expect(input).toBeEnabled();
    await userEvent.setup().type(input, 'next draft');
    expect(readEntryPage).toHaveBeenCalledTimes(1);
    finish();
    await waitFor(() => {
      expect(document.querySelector('.shead .proj')?.textContent).toBe(
        'Updated B',
      );
    });
    expect(input).toHaveValue('next draft');
    expect(vi.mocked(readEntryPage).mock.calls.at(-1)?.[1].at).toBe(500);
  });

  it('closes with Ctrl+Q in an empty message box and ignores other shortcuts', async () => {
    const user = userEvent.setup();
    await connectedApp();
    const message = screen.getByRole('textbox', { name: 'message' });
    await user.keyboard('draft{Control>}q{/Control}');
    expect(message).toHaveValue('draft');
    await user.clear(message);
    await user.keyboard('{Control>}d{Shift>}q{/Shift}{/Control}');
    expect(closeSession).not.toHaveBeenCalled();
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).toHaveBeenCalledOnce();
    expect(window.location.hash).toBe('#/');
  });

  it('protects the draft across tabs and closes from the agents tab after clearing it', async () => {
    const user = userEvent.setup();
    await connectedApp();
    const message = () => screen.getByRole('textbox', { name: 'message' });
    const agents = () => screen.getByRole('link', { name: 'agents' });
    await user.type(message(), 'keep this');
    await user.click(agents());
    await waitFor(() => {
      expect(screen.queryByRole('textbox')).toBeNull();
    });
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).not.toHaveBeenCalled();

    await user.click(screen.getByRole('link', { name: 'mirror' }));
    await waitFor(() => expect(message()).toHaveValue('keep this'));
    await user.clear(message());
    await user.click(agents());
    await waitFor(() => {
      expect(screen.queryByRole('textbox')).toBeNull();
    });
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).toHaveBeenCalledOnce();
    expect(vi.mocked(closeSession).mock.calls[0]?.[0]).toBe('session-a');
  });

  it('ignores Ctrl+Q while the draft loads', async () => {
    const user = userEvent.setup();
    vi.mocked(readSessionApplication).mockReturnValueOnce(
      new Promise(() => undefined),
    );
    await connectedApp();
    await user.click(
      screen.getByText('Session A', { selector: '.shead .proj' }),
    );
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).not.toHaveBeenCalled();
  });

  it('keeps Ctrl+Q blocked across tabs until a send finishes', async () => {
    const user = userEvent.setup();
    await connectedApp();
    let finish!: () => void;
    vi.mocked(sendText).mockImplementationOnce(
      (_session, id) =>
        new Promise((resolve) => {
          finish = () => {
            resolve({
              kind: 'message-delivery',
              status: 'sent',
              requestId: id,
            });
          };
        }),
    );
    await user.keyboard('testing.{Enter}');
    expect(screen.getByRole('button', { name: 'sending…' })).toBeDisabled();
    await user.click(screen.getByRole('link', { name: /^jobs/ }));
    await waitFor(() => {
      expect(screen.queryByRole('textbox')).toBeNull();
    });
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).not.toHaveBeenCalled();
    await user.click(screen.getByRole('link', { name: 'mirror' }));
    expect(await screen.findByRole('textbox', { name: 'message' })).toHaveValue(
      '',
    );
    expect(screen.getByRole('button', { name: 'sending…' })).toBeDisabled();
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).not.toHaveBeenCalled();
    finish();
    await screen.findByRole('button', { name: 'send' });
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).toHaveBeenCalledOnce();
  });

  it('ignores Ctrl+Q in a rename form and during key repeat or text composition', async () => {
    const user = userEvent.setup();
    await connectedApp();
    for (const flags of [{ repeat: true }, { isComposing: true }]) {
      document.dispatchEvent(
        new KeyboardEvent('keydown', { code: 'KeyQ', ctrlKey: true, ...flags }),
      );
    }
    const dialog = document.createElement('dialog');
    document.body.append(dialog);
    try {
      dialog.open = true;
      await user.keyboard('{Control>}q{/Control}');
    } finally {
      dialog.remove();
    }
    await user.click(screen.getByRole('button', { name: '✎ rename' }));
    await user.type(
      screen.getByRole('textbox', { name: 'session name' }),
      ' new',
    );
    await user.keyboard('{Control>}q{/Control}');
    await user.click(
      screen.getByText('Session A', { selector: '.shead .proj' }),
    );
    await user.keyboard('{Control>}q{/Control}');
    expect(closeSession).not.toHaveBeenCalled();
  });

  it.each(['Stop', 'Escape'])(
    'focuses the message box immediately on %s',
    async (action) => {
      const user = userEvent.setup();
      const session = wireSnapshot('session-a');
      vi.mocked(readSession).mockResolvedValueOnce(
        translateSessionSnapshot({
          ...session,
          session: { ...session.session, title: 'Session A' },
        }),
      );
      let finish: () => void = () => {
        throw new Error('No interrupt request');
      };
      vi.mocked(interrupt).mockImplementationOnce(
        (_session, id) =>
          new Promise((resolve) => {
            finish = () => {
              resolve({
                kind: 'interrupt',
                status: 'acknowledged',
                requestId: id,
                reason: null,
                corroborated: true,
                restoredText: action === 'Stop' ? 'old prompt' : '',
              });
            };
          }),
      );
      await connectedApp();
      const message = screen.getByRole('textbox', { name: 'message' });
      const stop = screen.getByRole('button', { name: '■ stop' });
      stop.focus();
      if (action === 'Stop') await user.click(stop);
      else await user.keyboard('{Escape}');
      expect(interrupt).toHaveBeenCalledOnce();
      expect(message).toHaveFocus();
      await user.keyboard('new prompt');
      finish();
      await waitFor(() => expect(stop).toBeEnabled());
      expect(message).toHaveFocus();
      expect(message).toHaveValue('new prompt');
    },
  );

  it('focuses the message box on open and switches past a suggestion', async () => {
    const user = userEvent.setup();
    const initial = application();
    vi.mocked(readSessionApplication).mockResolvedValueOnce({
      ...initial,
      terminal: {
        ...initial.terminal,
        inputState: { typedText: '', suggestion: 'run tests' },
      },
    });
    await connectedApp();
    const first = await screen.findByPlaceholderText('run tests');
    expect(first).toHaveFocus();

    await user.keyboard('{Control>}{Shift>}{ArrowRight}{/Shift}{/Control}');
    await waitFor(() => {
      expect(document.querySelector('.shead .proj')?.textContent).toBe(
        'Session B',
      );
    });
    expect(first).toHaveValue('');
    const second = screen.getByRole('textbox', { name: 'message' });
    await waitFor(() => {
      expect(second).toHaveFocus();
    });
    await user.keyboard('hello');
    expect(second).toHaveValue('hello');
  });

  it('shows a terminal session when its window tag arrives after its only start event', async () => {
    window.location.hash = '#/';
    render(App);
    await screen.findByText('Session A', { selector: '.scard *' });
    const manual = snapshot('manual', 'Started in the terminal');
    vi.mocked(readSession)
      .mockResolvedValueOnce({ ...manual, live: false, windowId: null })
      .mockResolvedValueOnce(manual);
    const stream = sources.find((s) => s.url.startsWith('/sessionData/stream'));
    stream?.dispatchEvent(
      new MessageEvent('sessionData', {
        data: JSON.stringify({ sessions: [wireSession('manual')], actors: [] }),
        lastEventId: '43',
      }),
    );
    await screen.findByText('Started in the terminal', {
      selector: '.scard *',
    });
    expect(window.location.hash).toBe('#/');
    expect(readSession).toHaveBeenCalledTimes(2);
    expect(readSessionList).toHaveBeenCalledOnce();
  });

  it('keeps the session list visible during a server restart', async () => {
    window.location.hash = '#/';
    render(App);
    const card = await screen.findByText('Session A', { selector: '.scard *' });
    vi.mocked(readSessionList).mockReturnValueOnce(
      new Promise(() => undefined),
    );
    const stream = sources.find((s) => s.url.startsWith('/sessionData/stream'));
    for (const boot of ['first', 'second']) {
      stream?.dispatchEvent(
        new MessageEvent('ready', { data: JSON.stringify({ boot_id: boot }) }),
      );
    }
    await waitFor(() => {
      expect(readSessionList).toHaveBeenCalledTimes(2);
    });
    expect(card.isConnected).toBe(true);
  });

  it('offers a reload only when a restart changes the frontend', async () => {
    await connectedApp();
    const ready = (boot: string) => {
      const global = sources
        .filter((s) => s.url.startsWith('/sessionData/stream'))
        .at(-1);
      global?.dispatchEvent(
        new MessageEvent('ready', { data: JSON.stringify({ boot_id: boot }) }),
      );
    };
    const reload = () =>
      screen.queryByRole('button', { name: 'Reload to update' });
    ready('first');
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(document.documentElement.outerHTML),
    );
    ready('second');
    await waitFor(() => {
      expect(
        sources.filter((s) => s.url.startsWith('/sessionData/stream')),
      ).toHaveLength(2);
    });
    expect(reload()).toBeNull();
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        '<script type="module" src="/static/build/assets/main-new.js"></script>',
      ),
    );
    ready('third');
    await waitFor(() => {
      expect(reload()).not.toBeNull();
    });
  });

  it('reopens both streams at their saved positions without a drop event', async () => {
    await connectedApp();
    await waitFor(() => {
      expect(sources).toHaveLength(2);
    });
    const previous = sources.slice();
    previous
      .find((s) => s.url.startsWith('/sessionData/stream'))
      ?.dispatchEvent(
        new MessageEvent('sessionData', {
          data: '{"sessions":[],"actors":[]}',
          lastEventId: '123',
        }),
      );
    document.dispatchEvent(new Event('visibilitychange'));
    expect(sources).toHaveLength(4);
    for (const source of previous) expect(source.close).toHaveBeenCalledOnce();
    expect(
      sources
        .slice(2)
        .map((source) => source.url)
        .sort(),
    ).toEqual([
      '/sessionData/session-a/stream?after_cursor=42&reset_on_backlog=true',
      '/sessionData/stream?after_cursor=123',
    ]);
    expect(readSessionList).toHaveBeenCalledOnce();
    expect(readEntryPage).toHaveBeenCalledOnce();
  });

  it('does not carry an armed close from session A to session B', async () => {
    const user = userEvent.setup();
    await connectedApp();

    // Arm the close on session A (first click of the two-click confirm).
    await user.click(screen.getByRole('button', { name: '✕ close' }));
    expect(
      screen.getByRole('button', { name: 'close session?' }),
    ).toBeVisible();

    // Switch to session B (for example with Ctrl+Shift+Right).
    await openSession('session-b', 'Session B');
    for (const source of sources) source.onopen?.();

    // Session B must start unarmed: one click must not close it.
    const button = await screen.findByRole('button', {
      name: /close/,
    });
    await user.click(button);
    expect(closeSession).not.toHaveBeenCalled();
  });

  it('closes the rename form of session A on session B', async () => {
    const user = userEvent.setup();
    await connectedApp();

    await user.click(screen.getByRole('button', { name: '✎ rename' }));
    expect(screen.getByRole('textbox', { name: 'session name' })).toHaveValue(
      'Session A',
    );

    await openSession('session-b', 'Session B');

    expect(
      screen.queryByRole('textbox', { name: 'session name' }),
    ).not.toBeInTheDocument();
    expect(renameSession).not.toHaveBeenCalled();
  });
});
