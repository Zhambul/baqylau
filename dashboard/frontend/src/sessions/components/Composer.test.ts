import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { launchSession } from '../../api/new-session';
import { translateSessionSnapshot } from '../../api/translators/session-data';
import { AppState } from '../../app/app-state.svelte';
import { sessionId } from '../../app/domain-ids';
import { wireSession, wireSnapshot } from '../../test/session-fixture';
import { SessionViewState } from '../session-view-state.svelte';
import Composer from './Composer.svelte';

const appState = new AppState('#/');

vi.mock('../../app/app-context', () => ({ getAppState: () => appState }));
vi.mock('../../api/new-session', () => ({ launchSession: vi.fn() }));
vi.mock('../../api/session-preferences', () => ({
  saveComposerDraft: vi.fn(() => Promise.resolve()),
  saveComposerDraftOnExit: vi.fn(() => true),
}));

function parkedView(): SessionViewState {
  const view = new SessionViewState(
    sessionId('session-one'),
    undefined,
    appState,
  );
  const snapshot = translateSessionSnapshot({
    ...wireSnapshot(),
    session: { ...wireSession(), state: 'finished' },
    live: false,
  });
  view.session = snapshot.session;
  view.live = false;
  view.capabilities = {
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
  return view;
}

describe('session composer', () => {
  afterEach(() => {
    vi.resetAllMocks();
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
});
