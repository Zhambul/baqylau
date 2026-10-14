import { describe, expect, it } from 'vitest';

import type { components } from '../api/generated/schema';
import { translateEntry } from '../api/translators/entries';
import { pendingAttention } from './attention';

type WireEntry = components['schemas']['EntryResponse'];

function envelope(
  cursor: number,
  type: WireEntry['type'],
  body: WireEntry['body'],
): WireEntry {
  return {
    entry_id: `entry-${String(cursor)}`,
    type,
    cursor,
    commit_cursor: cursor,
    actor_id: 'actor-lead',
    parent_actor_id: null,
    turn_id: 'turn-one',
    occurred_at: 1_700_000_000 + cursor,
    summary: null,
    body,
  };
}

const QUESTION = envelope(1, 'question_asked', {
  attention_id: 'attention-one',
  questions: [
    {
      question_id: 'q1',
      title: null,
      question: 'Which database?',
      multiple: false,
      free_text: true,
      choices: [{ label: 'SQLite', description: null }],
    },
  ],
});

const PLAN = envelope(2, 'plan_proposed', {
  attention_id: 'plan-one',
  plan: { text: '# Plan', media_type: 'text/markdown' },
});

function turnEnd(state: 'finished' | 'aborted') {
  return envelope(3, 'turn_finished', { state });
}

describe('pending attention after a turn end', () => {
  it('closes a question when its turn is aborted', () => {
    // Newest first, as the view keeps them.
    const entries = [turnEnd('aborted'), PLAN, QUESTION].map(translateEntry);
    const pending = pendingAttention(entries);
    expect(pending.question).toBeNull();
    expect(pending.plan).toBeNull();
  });

  it('keeps the question of another actor', () => {
    const otherTurnEnd = { ...turnEnd('aborted'), actor_id: 'actor-child' };
    const pending = pendingAttention(
      [otherTurnEnd, QUESTION].map(translateEntry),
    );
    expect(pending.question?.body.attentionId).toBe('attention-one');
  });

  it('closes a question but keeps a plan when its turn finishes', () => {
    const entries = [turnEnd('finished'), PLAN, QUESTION].map(translateEntry);
    const pending = pendingAttention(entries);
    expect(pending.question).toBeNull();
    expect(pending.plan?.body.attentionId).toBe('plan-one');
  });
});
