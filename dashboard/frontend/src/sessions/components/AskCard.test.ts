import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { answerQuestion } from '../../api/controls';
import { translateEntry } from '../../api/translators/entries';
import { AppState } from '../../app/app-state.svelte';
import { requestId, sessionId } from '../../app/domain-ids';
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
