import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { readPlanChoices } from '../../api/controls';
import { translateEntry } from '../../api/translators/entries';
import { AppState } from '../../app/app-state.svelte';
import { requestId, sessionId } from '../../app/domain-ids';
import type { PlanProposedEntry } from '../../entries/attention';
import { wireEntry } from '../../test/session-fixture';
import { SessionViewState } from '../session-view-state.svelte';
import PlanCard from './PlanCard.svelte';

vi.mock('../../api/controls', () => ({
  readPlanChoices: vi.fn(),
  decidePlan: vi.fn(),
}));

const FEEDBACK_PLACEHOLDER = 'feedback for requested changes…';

function planView(): SessionViewState {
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

function planEntry(attentionId: string): PlanProposedEntry {
  const entry = translateEntry({
    ...wireEntry(10),
    type: 'plan_proposed',
    body: {
      attention_id: attentionId,
      plan: { text: 'Step one', media_type: 'text/markdown' },
    },
  });
  if (entry.type !== 'plan_proposed')
    throw new Error('The fixture is not a plan.');
  return entry;
}

describe('plan card', () => {
  afterEach(() => {
    vi.resetAllMocks();
  });

  it('keeps the typed feedback for the plan after a tab switch', async () => {
    vi.mocked(readPlanChoices).mockResolvedValue({
      kind: 'plan-choices',
      requestId: requestId('request-one'),
      status: 'acknowledged',
      reason: null,
      choices: [
        { digit: '1', label: 'Yes', feedback: false },
        { digit: '3', label: 'No, keep planning', feedback: true },
      ],
    });
    const view = planView();
    const user = userEvent.setup();
    const mirror = render(PlanCard, {
      props: { entry: planEntry('plan-one'), view },
    });
    await user.type(
      await screen.findByPlaceholderText(FEEDBACK_PLACEHOLDER),
      'use the old API',
    );

    // The jobs tab ends the card; the mirror tab makes a new one.
    mirror.unmount();
    const again = render(PlanCard, {
      props: { entry: planEntry('plan-one'), view },
    });
    expect(
      await screen.findByPlaceholderText(FEEDBACK_PLACEHOLDER),
    ).toHaveValue('use the old API');

    // The feedback belongs to its plan only.
    again.unmount();
    render(PlanCard, { props: { entry: planEntry('plan-two'), view } });
    expect(
      await screen.findByPlaceholderText(FEEDBACK_PLACEHOLDER),
    ).toHaveValue('');
  });
});
