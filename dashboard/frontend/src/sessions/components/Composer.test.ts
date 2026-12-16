import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { tick } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { uploadAttachment } from '../../api/attachments';
import { sendText } from '../../api/controls';
import { launchSession } from '../../api/new-session';
import { saveComposerDraft } from '../../api/session-preferences';
import { translateSessionSnapshot } from '../../api/translators/session-data';
import { AppState } from '../../app/app-state.svelte';
import { type RequestId, sessionId } from '../../app/domain-ids';
import type { MessageSendOutcome } from '../../controls/model';
import type { SessionCapabilities } from '../../harnesses/model';
import { wireSession, wireSnapshot } from '../../test/session-fixture';
import { SessionViewState } from '../session-view-state.svelte';
import Composer from './Composer.svelte';

const appState = new AppState('#/');

vi.mock('../../app/app-context', () => ({ getAppState: () => appState }));
vi.mock('../../api/new-session', () => ({ launchSession: vi.fn() }));
vi.mock('../../api/controls', () => ({ sendText: vi.fn() }));
vi.mock('../../api/attachments', () => ({
  uploadAttachment: vi.fn(),
  resolveClipboardFiles: vi.fn(() => Promise.resolve([])),
}));
vi.mock('../../api/session-preferences', () => ({
  saveComposerDraft: vi.fn(() => Promise.resolve()),
  saveComposerDraftOnExit: vi.fn(() => true),
}));

const CAPABILITIES: SessionCapabilities = {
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
};

function parkedView(): SessionViewState {
  return sessionView(false);
}

function sessionView(live: boolean): SessionViewState {
  const view = new SessionViewState(
    sessionId('session-one'),
    undefined,
    appState,
  );
  const snapshot = translateSessionSnapshot({
    ...wireSnapshot(),
    session: { ...wireSession(), state: live ? 'running' : 'finished' },
    live,
  });
  view.session = snapshot.session;
  view.live = live;
  view.capabilities = CAPABILITIES;
  return view;
}

function savedDrafts(): string[] {
  return vi.mocked(saveComposerDraft).mock.calls.map((call) => call[1]);
}

function unconfirmed(id: RequestId): MessageSendOutcome {
  return {
    kind: 'basic',
    requestId: id,
    status: 'indeterminate',
    reason: 'no submit confirmation',
  };
}

async function send(
  outcome: (id: RequestId, view: SessionViewState) => MessageSendOutcome,
): Promise<SessionViewState> {
  appState.connection = 'connected';
  vi.mocked(saveComposerDraft).mockResolvedValue(true);
  const view = sessionView(true);
  vi.mocked(sendText).mockImplementation((_session, id) =>
    Promise.resolve(outcome(id, view)),
  );
  const user = userEvent.setup();
  render(Composer, { props: { view } });

  await user.type(screen.getByRole('textbox'), 'run the tests');
  await user.click(screen.getByRole('button', { name: 'send' }));
  await waitFor(() => {
    expect(sendText).toHaveBeenCalledOnce();
  });
  return view;
}

describe('session composer', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.resetAllMocks();
  });

  it('keeps focus and saves only the latest edit after a disconnect', async () => {
    appState.connection = 'connected';
    vi.mocked(saveComposerDraft).mockResolvedValue(true);
    const user = userEvent.setup();
    render(Composer, { props: { view: sessionView(true) } });
    const input = screen.getByRole('textbox');
    const button = screen.getByRole('button', { name: 'send' });
    await user.type(input, 'keep');
    appState.connection = 'disconnected';
    await tick();

    expect(input).toHaveFocus();
    expect(button).toBeDisabled();
    await user.keyboard(' typing{Enter}');
    expect(sendText).not.toHaveBeenCalled();
    expect(input).toHaveValue('keep typing');
    expect(screen.getByRole('status')).toHaveTextContent('Reconnecting');
    expect(screen.queryByRole('alert')).toBeNull();

    appState.connection = 'connecting';
    await tick();
    expect(savedDrafts()).toEqual([]);
    appState.connection = 'connected';
    await tick();
    expect(savedDrafts()).toEqual(['keep typing']);
    expect(input).toHaveFocus();
    expect(button).toBeEnabled();
    expect(screen.queryByRole('status')).toBeNull();
    expect(sendText).not.toHaveBeenCalled();
  });

  it('waits for the connection when the draft timer expires offline', async () => {
    vi.useFakeTimers();
    appState.connection = 'disconnected';
    vi.mocked(saveComposerDraft).mockResolvedValue(true);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(Composer, { props: { view: parkedView() } });
    const input = screen.getByRole('textbox');
    await user.type(input, 'one');
    await vi.advanceTimersByTimeAsync(500);
    await user.keyboard(' more');
    await vi.advanceTimersByTimeAsync(500);
    expect(savedDrafts()).toEqual([]);
    expect(
      screen.getByRole('button', { name: 'resume & send' }),
    ).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('Reconnecting');

    appState.connection = 'connected';
    await tick();
    expect(savedDrafts()).toEqual(['one more']);
    expect(launchSession).not.toHaveBeenCalled();
  });

  it('retries a failed save with the same sequence after the stream returns', async () => {
    appState.connection = 'connected';
    vi.mocked(saveComposerDraft)
      .mockRejectedValueOnce(new Error('request failed'))
      .mockResolvedValue(true);
    const user = userEvent.setup();
    render(Composer, { props: { view: sessionView(true) } });
    await user.type(screen.getByRole('textbox'), 'draft');
    expect(await screen.findByRole('status')).toHaveTextContent(
      'could not save',
    );
    expect(screen.queryByText('request failed')).toBeNull();

    appState.connection = 'disconnected';
    await tick();
    expect(screen.getByRole('status')).toHaveTextContent('Reconnecting');
    appState.connection = 'connected';
    await waitFor(() => {
      expect(screen.queryByRole('status')).toBeNull();
    });
    expect(savedDrafts()).toEqual(['draft', 'draft']);
    const [first, retry] = vi.mocked(saveComposerDraft).mock.calls;
    expect(retry).toEqual(first);
  });

  it('keeps a session without message support read-only during a disconnect', () => {
    appState.connection = 'disconnected';
    const view = sessionView(true);
    view.capabilities = { ...CAPABILITIES, send: false };
    render(Composer, { props: { view } });
    expect(screen.getByRole('textbox')).toBeDisabled();
  });

  it('does not give back the text of a send that the session did not confirm', async () => {
    const view = await send(unconfirmed);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'check the terminal before you send it again',
      );
    });
    expect(screen.getByRole('textbox')).toHaveValue('');
    expect(savedDrafts()).not.toContain('run the tests');
    // The feed keeps the prompt, so the person can see and copy the text.
    expect(view.pendingPrompts.map((prompt) => prompt.text)).toEqual([
      'run the tests',
    ]);
  });

  it('clears the notice of an unconfirmed send when the feed settles its prompt', async () => {
    const view = await send(unconfirmed);
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('check the terminal');
    });

    // The delivered prompt comes in the feed.
    const [pending] = view.pendingPrompts;
    if (pending !== undefined)
      view.settlePendingPrompt(pending.requestId, 'reconciled');

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
  });

  it('shows no notice for an unconfirmed send that the feed settled before the result', async () => {
    await send((id, view) => {
      // The delivered prompt comes before the send result.
      view.settlePendingPrompt(id, 'reconciled');
      return unconfirmed(id);
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'send' })).toBeVisible();
    });
    expect(screen.getByRole('textbox')).toHaveValue('');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('gives back the text of a send that the session rejected', async () => {
    const view = await send((id) => ({
      kind: 'basic',
      requestId: id,
      status: 'rejected',
      reason: null,
    }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'the session rejected the message',
      );
    });
    expect(screen.getByRole('textbox')).toHaveValue('run the tests');
    expect(savedDrafts().at(-1)).toBe('run the tests');
    expect(view.pendingPrompts).toEqual([]);
  });

  it.each(['sent', 'rejected', 'failed'])(
    'keeps the next draft when a slow send is %s',
    async (result) => {
      appState.connection = 'connected';
      vi.mocked(saveComposerDraft).mockResolvedValue(true);
      let finish: () => void = () => {
        throw new Error('Send did not start');
      };
      vi.mocked(sendText).mockImplementationOnce(
        (_session, id) =>
          new Promise((resolve, reject) => {
            finish = () => {
              if (result === 'failed') reject(new Error('offline'));
              else if (result === 'rejected')
                resolve({
                  kind: 'basic',
                  requestId: id,
                  status: 'rejected',
                  reason: null,
                });
              else
                resolve({
                  kind: 'message-delivery',
                  requestId: id,
                  status: 'sent',
                });
            };
          }),
      );
      const user = userEvent.setup();
      const view = sessionView(true);
      render(Composer, { props: { view } });
      const input = screen.getByRole('textbox');
      await user.type(input, 'first{Enter}');
      expect(input).toBeEnabled();
      expect(input).toHaveFocus();
      expect(input).toHaveValue('');
      expect(view.pendingPrompts[0]?.text).toBe('first');
      await user.keyboard('second{Enter}');
      expect(sendText).toHaveBeenCalledOnce();
      finish();
      await waitFor(() => {
        expect(screen.getByRole('button', { name: 'send' })).toBeEnabled();
      });
      expect(input).toHaveValue('second');
      expect(input).toHaveFocus();
      if (result !== 'sent')
        expect(screen.getByRole('alert')).toHaveTextContent('first');
      await waitFor(() => {
        expect(savedDrafts().at(-1)).toBe('second');
      });
    },
  );

  it('clears the text of a send that the session confirmed', async () => {
    const view = await send((id) => ({
      kind: 'message-delivery',
      requestId: id,
      status: 'sent',
    }));

    await waitFor(() => {
      expect(screen.getByRole('textbox')).toHaveValue('');
    });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(view.pendingPrompts.map((prompt) => prompt.confirmed)).toEqual([
      true,
    ]);
  });

  it('ends a resume when the same session view becomes live', async () => {
    appState.connection = 'connected';
    vi.mocked(launchSession).mockResolvedValue({
      status: 'started',
      windowId: '7',
      reason: null,
    });
    const view = parkedView();
    const user = userEvent.setup();
    render(Composer, { props: { view } });

    await user.type(screen.getByRole('textbox'), 'continue');
    await user.click(screen.getByRole('button', { name: 'resume & send' }));
    await waitFor(() => {
      expect(launchSession).toHaveBeenCalledOnce();
    });
    expect(screen.getByRole('button', { name: 'resuming…' })).toBeDisabled();

    // The resume keeps the session id, so the same view gets the live state.
    view.live = true;

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'send' })).toBeVisible();
    });
    expect(screen.getByRole('textbox')).toHaveValue('');
  });

  it('sends a file that the person attached before a tab switch', async () => {
    appState.connection = 'connected';
    vi.mocked(saveComposerDraft).mockResolvedValue(true);
    vi.mocked(uploadAttachment).mockResolvedValue({
      localPath: '/uploads/shot.png',
      displayName: 'shot.png',
      mediaType: 'image/png',
      isImage: true,
    });
    vi.mocked(sendText).mockImplementation((_session, id) =>
      Promise.resolve({
        kind: 'message-delivery',
        requestId: id,
        status: 'sent',
      }),
    );
    const view = sessionView(true);
    vi.spyOn(view, 'uploadLimit', 'get').mockReturnValue(10_000_000);
    view.harness = {
      name: 'claude-code',
      displayName: 'claude',
      launchable: true,
      defaultForLaunch: true,
      supportsAttachments: true,
      supportsAccounts: false,
      supportsTerminalInput: true,
      supportsReadableCompactionContext: false,
      requiresInitialMessage: false,
      capabilities: CAPABILITIES,
    };
    const user = userEvent.setup();
    const mirror = render(Composer, { props: { view } });
    const picker =
      mirror.container.querySelector<HTMLInputElement>('input[type=file]');
    if (picker === null) throw new Error('The composer has no file input.');
    await user.upload(
      picker,
      new File(['png'], 'shot.png', { type: 'image/png' }),
    );
    // With no text, only a ready file turns the send button on.
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'send' })).toBeEnabled();
    });

    // The jobs tab ends the composer; the mirror tab makes a new one.
    mirror.unmount();
    render(Composer, { props: { view } });
    await user.type(screen.getByRole('textbox'), 'look at this');
    await user.click(screen.getByRole('button', { name: 'send' }));

    await waitFor(() => {
      expect(sendText).toHaveBeenCalledOnce();
    });
    const attachments = vi.mocked(sendText).mock.calls[0]?.[3] ?? [];
    expect(attachments.map((attachment) => attachment.localPath)).toEqual([
      '/uploads/shot.png',
    ]);
  });
});
