import { flushSync } from 'svelte';
import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { answerQuestion } from '../../api/controls';
import { saveDialogDraft } from '../../api/session-preferences';
import { translateEntry } from '../../api/translators/entries';
import { decodeSessionApplicationFrame } from '../../api/stream-decoder';
import { AppState } from '../../app/app-state.svelte';
import { requestId, sessionId } from '../../app/domain-ids';
import type { QuestionAskedEntry } from '../../entries/attention';
import { wireEntry } from '../../test/session-fixture';
import { SessionViewState } from '../session-view-state.svelte';
import AskCard from './AskCard.svelte';

vi.mock('../../api/controls', async () => {
  const actual =
    await vi.importActual<typeof import('../../api/controls')>(
      '../../api/controls',
    );
  return { ...actual, answerQuestion: vi.fn() };
});
vi.mock('../../api/session-preferences', () => ({
  saveDialogDraft: vi.fn(() => Promise.resolve()),
}));
vi.mock('../../api/browser-telemetry', () => ({
  recordOptimisticAction: vi.fn(() => Promise.resolve()),
  recordClientFailure: vi.fn(() => Promise.resolve()),
}));

describe('single-choice question card', () => {
  afterEach(() => {
    vi.resetAllMocks();
  });

  it('sends the picked choice, not the text that the choice replaced', async () => {
    vi.mocked(answerQuestion).mockResolvedValue({
      kind: 'basic',
      requestId: requestId('request-one'),
      status: 'acknowledged',
      reason: null,
    });
    const view = new SessionViewState(
      sessionId('session-one'),
      undefined,
      new AppState('#/'),
    );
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
    const entry = translateEntry({
      ...wireEntry(5),
      type: 'question_asked',
      body: {
        attention_id: 'attention-one',
        questions: [
          {
            question_id: 'q1',
            title: null,
            question: 'Which database?',
            multiple: false,
            free_text: true,
            choices: [
              { label: 'Postgres', description: null },
              { label: 'SQLite', description: null },
            ],
          },
        ],
      },
    });
    if (entry.type !== 'question_asked')
      throw new Error('The fixture is not a question.');
    const user = userEvent.setup();
    render(AskCard, { props: { entry, view } });

    await user.type(
      screen.getByPlaceholderText('or type your own answer…'),
      'MySQL maybe',
    );
    await user.click(screen.getByRole('button', { name: /SQLite/ }));
    // The card now shows SQLite as the picked answer.
    expect(screen.getByRole('button', { name: /SQLite/ })).toHaveClass('on');
    expect(
      screen.getByPlaceholderText('or type your own answer…'),
    ).not.toHaveClass('on');

    await user.click(screen.getByRole('button', { name: 'submit answer' }));

    const answers = vi.mocked(answerQuestion).mock.calls[0]?.[4];
    expect(answers).toEqual([{ selected: ['SQLite'], other: '' }]);
  });
});

function permission(
  cursor: number,
  attentionId: string,
  text: string,
): QuestionAskedEntry {
  const entry = translateEntry({
    ...wireEntry(cursor),
    type: 'question_asked',
    body: {
      attention_id: attentionId,
      questions: [
        {
          question_id: `${attentionId}-q`,
          title: null,
          question: text,
          multiple: false,
          free_text: false,
          choices: [
            { label: 'Allow', description: null },
            { label: 'Deny', description: null },
          ],
        },
      ],
    },
  });
  if (entry.type !== 'question_asked')
    throw new Error('The fixture is not a question.');
  return entry;
}

function answeringView(): SessionViewState {
  const view = new SessionViewState(
    sessionId('session-one'),
    undefined,
    new AppState('#/'),
  );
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

describe('question card state', () => {
  afterEach(() => {
    vi.resetAllMocks();
  });

  it('shows the saved draft when the application arrives after the card', () => {
    const view = answeringView();
    render(AskCard, {
      props: { entry: permission(5, 'attention-one', 'Run git push?'), view },
    });

    view.application = decodeSessionApplicationFrame(
      JSON.stringify({
        preferences: {
          view_mode: 'default',
          notifications_muted: false,
          tasks_hidden: false,
          goal_hidden: false,
        },
        composer: { draft: null, queue: null },
        dialog: {
          draft: {
            attention_id: 'attention-one',
            answers: [{ selected: ['Deny'], other: '' }],
            origin: 'client-other',
          },
        },
        terminal: { window_id: null, input_state: null },
        errors: [],
      }),
    );
    flushSync();

    expect(screen.getByRole('button', { name: /Deny/ })).toHaveClass('on');
  });

  it('saves the picked answer when a tab switch ends the card', async () => {
    const view = answeringView();
    const user = userEvent.setup();
    const card = render(AskCard, {
      props: { entry: permission(3, 'per-three', 'Run git push?'), view },
    });
    await user.click(screen.getByRole('button', { name: /Deny/ }));

    // The person opens the jobs tab before the save delay ends.
    card.unmount();

    expect(saveDialogDraft).toHaveBeenCalledWith(
      view.sessionId,
      'per-three',
      view.clientId,
      [{ selected: ['Deny'], other: '' }],
    );
  });

  it('lets the person answer the next open question after an answer', async () => {
    vi.mocked(answerQuestion).mockResolvedValue({
      kind: 'basic',
      requestId: requestId('request-one'),
      status: 'acknowledged',
      reason: null,
    });
    const view = answeringView();
    const user = userEvent.setup();
    const card = render(AskCard, {
      props: { entry: permission(3, 'per-three', 'Run git push?'), view },
    });
    await user.click(screen.getByRole('button', { name: /Allow/ }));
    await user.click(screen.getByRole('button', { name: 'submit answer' }));

    // The answer row comes, and the older open question goes to this card.
    await card.rerender({
      entry: permission(2, 'per-two', 'Run rm -rf dist?'),
      view,
    });

    await user.click(screen.getByRole('button', { name: /Deny/ }));
    expect(screen.getByRole('button', { name: /Deny/ })).toHaveClass('on');
    expect(screen.getByRole('button', { name: 'submit answer' })).toBeEnabled();
  });
});
