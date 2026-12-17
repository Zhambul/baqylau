import { describe, expect, it } from 'vitest';

import { actorId, entryId } from '../app/domain-ids';
import type { ViewMode } from '../application/session-model';
import type { Entry } from './model';
import { buildFeedItems, planDensity } from './feed-model';

function message(
  id: string,
  role: 'user' | 'assistant' | 'system' | 'peer',
  phase: 'prompt' | 'intermediate' | 'end_turn' | 'synthetic' | null,
  text = id,
): Extract<Entry, { readonly type: 'message' }> {
  return {
    type: 'message',
    entryId: entryId(id),
    cursor: Number(id),
    commitCursor: Number(id),
    actorId: actorId('lead'),
    parentActorId: null,
    turnId: 'turn',
    occurredAt: Number(id),
    summary: null,
    body: {
      messageId: `message-${id}`,
      role,
      phase,
      content: { text, mediaType: 'text/plain' },
      recipientActorId: null,
      replyTo: null,
    },
  };
}

function extensionRow(id: string): Entry {
  return {
    type: 'extension',
    entryId: entryId(id),
    cursor: Number(id),
    commitCursor: Number(id),
    actorId: actorId('lead'),
    parentActorId: null,
    turnId: 'turn',
    occurredAt: Number(id),
    summary: 'adapters logs',
    body: {
      owner: 'baqylau.adapters',
      entryType: 'baqylau.adapters.invocation',
      sourceEventId: `event-${id}`,
      document: '{}',
    },
  };
}

function compaction(
  id: string,
  type: 'compaction_started' | 'compaction_finished',
): Entry {
  const common = {
    entryId: entryId(id),
    cursor: Number(id),
    commitCursor: Number(id),
    actorId: actorId('lead'),
    parentActorId: null,
    turnId: null,
    occurredAt: Number(id),
    summary: null,
  } as const;
  return type === 'compaction_started'
    ? { ...common, type, body: { beforeTokens: 100 } }
    : {
        ...common,
        type,
        body: { beforeTokens: 100, afterTokens: 20, context: null },
      };
}

function skillEntry(
  id: string,
  type: 'skill_started' | 'skill_finished',
): Entry {
  const common = {
    entryId: entryId(id),
    cursor: Number(id),
    commitCursor: Number(id),
    actorId: actorId('lead'),
    parentActorId: null,
    turnId: 'turn',
    occurredAt: Number(id),
    summary: null,
  } as const;
  return type === 'skill_started'
    ? {
        ...common,
        type,
        body: {
          skillId: 'skill-one',
          name: 'audit-debug',
          arguments: {
            text: 'proof',
            mediaType: 'text/plain',
          },
        },
      }
    : {
        ...common,
        type,
        body: {
          skillId: 'skill-one',
          state: 'succeeded',
          result: { text: '{}', mediaType: 'text/plain' },
        },
      };
}

describe('feed density', () => {
  const stopHook = message(
    '3',
    'system',
    'synthetic',
    '<hook_prompt hook_run_id="stop:27">Check the wiki.</hook_prompt>',
  );

  it('reuses unchanged rows and applies new display options', () => {
    const prompt = message('1', 'user', 'prompt');
    const reply = message('2', 'assistant', 'end_turn');
    const initial = buildFeedItems([prompt], new Map(), []);
    const first = planDensity(initial, 'focus', false, new Set());
    const items = buildFeedItems([reply, prompt], new Map(), []);
    const next = planDensity(items, 'focus', true, new Set());
    expect(next[1]).toBe(first[0]);
    expect(next[0]).toMatchObject({ extraClass: 'vdim' });
    const settled = planDensity(items, 'focus', false, new Set());
    expect(settled[0]).toMatchObject({ extraClass: '' });
    const verbose = planDensity(items, 'verbose', false, new Set());
    expect(verbose[0]).toMatchObject({ defaultOpen: true });
  });

  it('includes browser interactions in a focused run summary', () => {
    const browser: Entry = {
      type: 'browser',
      entryId: entryId('browser-refresh'),
      cursor: 1,
      commitCursor: 1,
      actorId: actorId('lead'),
      parentActorId: null,
      turnId: 'turn',
      occurredAt: 1,
      summary: null,
      body: {
        action: 'Refresh the fixture application',
        state: 'succeeded',
        result: { text: 'snapshot', mediaType: 'text/plain' },
      },
    };
    const items = buildFeedItems([browser], new Map(), []);

    expect(planDensity(items, 'focus', false, new Set())).toMatchObject([
      {
        kind: 'summary',
        summary: {
          fragments: [
            { verb: 'Used', count: 1, singular: 'tool', plural: 'tools' },
          ],
        },
      },
    ]);
  });

  it('shows question text for each recorded answer', () => {
    const common = {
      actorId: actorId('lead'),
      parentActorId: null,
      turnId: 'turn',
      occurredAt: 1,
      summary: null,
    } as const;
    const entries: readonly Entry[] = [
      {
        ...common,
        type: 'question_answered',
        entryId: entryId('answer'),
        cursor: 2,
        commitCursor: 2,
        body: {
          attentionId: 'attention',
          answers: [
            { questionId: '0', labels: ['All 120'] },
            { questionId: '1', labels: ['No comment'] },
          ],
          feedback: null,
        },
      },
      {
        ...common,
        type: 'question_asked',
        entryId: entryId('question'),
        cursor: 1,
        commitCursor: 1,
        body: {
          attentionId: 'attention',
          questions: [
            {
              questionId: '0',
              title: null,
              question: 'Which incidents do I close to Done?',
              multiple: false,
              choices: [],
              freeText: true,
            },
            {
              questionId: '1',
              title: null,
              question: 'Add a comment on each closed incident?',
              multiple: false,
              choices: [],
              freeText: true,
            },
          ],
        },
      },
    ];

    // An older page can add the question after the answer is on screen.
    const partial = buildFeedItems(entries.slice(0, 1), new Map(), [])[0];
    const answer = buildFeedItems(entries, new Map(), [])[0];
    expect(answer).not.toBe(partial);

    expect(answer?.kind).toBe('message');
    if (answer?.kind !== 'message') throw new Error('answer is not a message');
    expect(answer.body).toEqual({
      kind: 'answers',
      answers: [
        {
          questionId: '0',
          question: 'Which incidents do I close to Done?',
          labels: ['All 120'],
        },
        {
          questionId: '1',
          question: 'Add a comment on each closed incident?',
          labels: ['No comment'],
        },
      ],
      feedback: null,
    });
  });

  it('shows intermediate messages with the actions in feed order', () => {
    const items = buildFeedItems(
      [
        message('7', 'assistant', 'end_turn'),
        skillEntry('6', 'skill_finished'),
        message('5', 'assistant', 'intermediate'),
        message('4', 'system', 'synthetic'),
        skillEntry('3', 'skill_started'),
        message('2', 'assistant', 'intermediate'),
        message('1', 'user', 'prompt'),
      ],
      new Map(),
      [],
    );
    const key = 'skill:skill-one';
    expect(planDensity(items, 'focus', false, new Set())).toMatchObject([
      { item: { key: '7' } },
      {
        summary: {
          key,
          fragments: [
            { count: 1, singular: 'skill' },
            { count: 2, plural: 'messages' },
          ],
        },
      },
      { item: { key: '1' } },
    ]);
    expect(planDensity(items, 'focus', false, new Set([key]))).toMatchObject([
      { item: { key: '7' }, extraClass: '' },
      { summary: { open: true } },
      { item: { key: '5' }, extraClass: 'vrun' },
      { item: { key }, extraClass: 'vrun' },
      { item: { key: '2' }, extraClass: 'vrun vrun-last' },
      { item: { key: '1' }, extraClass: '' },
    ]);
  });

  it('keeps the live update visible and times only the actions', () => {
    const entries = [
      message('4', 'assistant', 'intermediate'),
      skillEntry('3', 'skill_started'),
      message('2', 'assistant', 'intermediate'),
    ];
    const open = new Set(['skill:skill-one']);
    const first = buildFeedItems(entries.slice(1), new Map(), []);
    expect(planDensity(first, 'focus', true, open)).toMatchObject([
      { summary: { open: true, anchor: 3 } },
      { item: { key: 'skill:skill-one' } },
      { item: { key: '2' }, extraClass: 'vdim vrun vrun-last' },
    ]);
    const items = buildFeedItems(entries, new Map(), []);
    expect(planDensity(items, 'focus', true, open)).toMatchObject([
      { summary: { open: true, anchor: 3 } },
      { item: { key: '4' }, extraClass: 'vdim vrun' },
      { item: { key: 'skill:skill-one' } },
      { item: { key: '2' }, extraClass: 'vrun vrun-last' },
    ]);
    expect(planDensity(items, 'focus', true, new Set())).toMatchObject([
      { summary: { running: true, anchor: 3 } },
      { item: { key: '4' }, extraClass: 'vdim' },
    ]);
    const done = buildFeedItems(
      [skillEntry('5', 'skill_finished'), ...entries],
      new Map(),
      [],
    );
    expect(planDensity(done, 'focus', true, new Set())).toMatchObject([
      { summary: { running: false, anchor: 0 } },
      { item: { key: '4' } },
    ]);
  });

  it('can open earlier updates even when there are no actions', () => {
    const items = buildFeedItems(
      [
        message('3', 'assistant', 'end_turn'),
        message('2', 'assistant', 'intermediate'),
        message('1', 'user', 'prompt'),
      ],
      new Map(),
      [],
    );
    expect(planDensity(items, 'focus', false, new Set(['2']))).toMatchObject([
      { item: { key: '3' } },
      {
        summary: { open: true, fragments: [{ count: 1, singular: 'message' }] },
      },
      { item: { key: '2' }, extraClass: 'vrun vrun-last' },
      { item: { key: '1' } },
    ]);
  });

  it('keeps the answer before a Stop hook in focus mode', () => {
    const items = buildFeedItems(
      [
        message('5', 'assistant', 'end_turn', 'Wiki updated.'),
        message('4', 'assistant', 'intermediate', 'I will check the wiki.'),
        stopHook,
        message('2', 'assistant', 'end_turn', 'The check passed.'),
        message('1', 'user', 'prompt'),
      ],
      new Map(),
      [],
    );
    const keys = (mode: ViewMode) =>
      planDensity(items, mode, false, new Set()).flatMap((unit) =>
        unit.kind === 'item' ? [unit.item.key] : [],
      );

    expect(keys('focus')).toEqual(['2', '1']);
    expect(keys('standard')).toEqual(['5', '4', '2', '1']);
    expect(keys('verbose')).toEqual(['5', '4', '3', '2', '1']);
  });

  it('shows the latest reply to a new prompt in the same turn after a Stop hook', () => {
    const items = buildFeedItems(
      [
        message('6', 'assistant', 'end_turn'),
        message('5', 'user', 'prompt'),
        message('4', 'assistant', 'intermediate'),
        stopHook,
        message('2', 'assistant', 'end_turn'),
        message('1', 'user', 'prompt'),
      ],
      new Map(),
      [],
    );
    expect(planDensity(items, 'focus', true, new Set())).toMatchObject([
      { item: { key: '6' }, extraClass: 'vdim' },
      { item: { key: '5' } },
      { summary: { key: '4' } },
      { item: { key: '2' }, extraClass: '' },
      { item: { key: '1' } },
    ]);
  });

  it('keeps the latest reply if there is no final answer before the hook', () => {
    const items = buildFeedItems(
      [
        message('4', 'assistant', 'end_turn'),
        stopHook,
        message('2', 'assistant', 'intermediate'),
        message('1', 'user', 'prompt'),
      ],
      new Map(),
      [],
    );
    expect(planDensity(items, 'focus', false, new Set())).toMatchObject([
      { item: { key: '4' } },
      { summary: { key: '2' } },
      { item: { key: '1' } },
    ]);
  });

  it('folds and counts only the extension rows that a package names', () => {
    const items = buildFeedItems(
      [extensionRow('3'), extensionRow('2'), message('1', 'user', 'prompt')],
      new Map(),
      [],
    );
    const count = {
      extension_id: 'baqylau.adapters',
      entry_type: 'baqylau.adapters.invocation',
      active: 'running',
      done: 'ran',
      singular: 'adapters command',
      plural: 'adapters commands',
    };

    const counted = planDensity(items, 'standard', false, new Set(), [count]);
    const silent = planDensity(items, 'standard', false, new Set());

    expect(counted).toMatchObject([
      {
        kind: 'summary',
        summary: {
          fragments: [{ verb: 'Ran', count: 2, plural: 'adapters commands' }],
        },
      },
      { kind: 'item' },
    ]);
    expect(silent.map((unit) => unit.kind)).toEqual(['item', 'item', 'item']);
  });

  it('hides synthetic prompts outside verbose mode', () => {
    const items = buildFeedItems(
      [message('2', 'system', 'synthetic'), message('1', 'user', 'prompt')],
      new Map(),
      [],
    );
    expect(planDensity(items, 'standard', false, new Set())).toHaveLength(1);
    expect(planDensity(items, 'verbose', false, new Set())).toHaveLength(2);
  });

  it('shows one finish for a legacy duplicated compaction', () => {
    const items = buildFeedItems(
      [
        compaction('3', 'compaction_finished'),
        compaction('2', 'compaction_finished'),
        compaction('1', 'compaction_started'),
      ],
      new Map(),
      [],
    );

    expect(
      items.map((item) =>
        item.kind === 'block' && item.header.kind === 'note'
          ? item.header.label
          : '',
      ),
    ).toEqual([
      'Context compacted · 100 → 20 tokens',
      'Compacting the context…',
    ]);
  });

  it('folds a Claude skill lifecycle and its legacy system output into one Skill item', () => {
    const loadedSkill = message('4', 'system', 'synthetic');
    const entries: readonly Entry[] = [
      {
        ...loadedSkill,
        body: {
          ...loadedSkill.body,
          content: {
            text: [
              'Base directory for this skill: /work/.claude/skills/audit-debug',
              '---',
              'name: audit-debug',
              '---',
              'Do the audit.',
              'ARGUMENTS: proof',
            ].join('\n'),
            mediaType: 'text/plain',
          },
        },
      },
      skillEntry('3', 'skill_finished'),
      skillEntry('1', 'skill_started'),
    ];

    const items = buildFeedItems(entries, new Map(), []);

    expect(items).toHaveLength(1);
    const skill = items[0];
    expect(skill?.kind).toBe('block');
    if (skill?.kind !== 'block') throw new Error('skill is not a block');
    expect(skill.header).toEqual({ kind: 'note', label: 'Skill' });
    expect(skill.summary).toBe('audit-debug');
    expect(skill.state).toBe('succeeded');
    expect(skill.body).toEqual({
      kind: 'skill',
      arguments: { text: 'proof', mediaType: 'text/plain' },
      output: {
        text: [
          'Base directory for this skill: /work/.claude/skills/audit-debug',
          '---',
          'name: audit-debug',
          '---',
          'Do the audit.',
        ].join('\n'),
        mediaType: 'text/plain',
      },
    });
  });

  it('folds a Codex skill start and loaded file result into the same Skill item', () => {
    const finished = skillEntry('2', 'skill_finished');
    if (finished.type !== 'skill_finished')
      throw new Error('finished skill fixture has the wrong type');
    const items = buildFeedItems(
      [
        {
          ...finished,
          body: {
            ...finished.body,
            result: {
              text: '<skill>\nloaded instructions\n</skill>',
              mediaType: 'text/plain',
            },
          },
        },
        skillEntry('1', 'skill_started'),
      ],
      new Map(),
      [],
    );

    expect(items).toHaveLength(1);
    expect(items[0]?.body).toMatchObject({
      kind: 'skill',
      output: { text: '<skill>\nloaded instructions\n</skill>' },
    });
  });

  it('shows a teammate message as a message of its sender', () => {
    // A <teammate-message> has the role peer, no phase and no recipient.
    const items = buildFeedItems(
      [message('7', 'peer', null)],
      new Map([[actorId('lead'), 'reviewer']]),
      [],
    );

    expect(items[0]?.kind === 'message' ? items[0].label : null).toBe(
      'reviewer',
    );
    expect(planDensity(items, 'standard', false, new Set())).toHaveLength(1);
  });
});
