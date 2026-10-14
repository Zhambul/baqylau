import { describe, expect, it } from 'vitest';

import type { UsageRow, UsageWindow } from './model';
import { usageColumns, usageTracks } from './usage-layout';

function window(
  key: string,
  minutes: number,
  scope: UsageWindow['scope'] = 'account',
): UsageWindow {
  return {
    key,
    label: key,
    usedPercent: '1',
    resetsAt: null,
    durationMinutes: minutes,
    scope,
    modelId: scope === 'model' ? key.replace('seven_day_', '') : null,
  };
}

function row(harness: string, windows: readonly UsageWindow[]): UsageRow {
  return {
    harness,
    accountId: null,
    displayName: harness,
    switchable: false,
    defaultForLaunch: false,
    plan: null,
    windows,
    schedulingScore: null,
    schedulingAllowed: true,
    limit: null,
    authenticationError: null,
    collectionError: null,
  };
}

describe('account usage layout', () => {
  it('aligns different host keys by duration and puts model caps last', () => {
    const columns = usageColumns([
      row('claude', [
        window('five_hour', 300),
        window('seven_day', 10_080),
        window('seven_day_fable', 10_080, 'model'),
      ]),
      row('codex', [window('w10080', 10_080), window('w43200', 43_200)]),
    ]);

    // Before, the model cap sat between 7d and 30d, so each host without
    // that cap had a hole in the middle of its row.
    expect(columns.map((column) => column.slot)).toEqual([
      'account:m300',
      'account:m10080',
      'account:m43200',
      'model:m10080:fable',
    ]);
    expect(columns[1]?.hosts).toEqual(new Set(['claude', 'codex']));
  });

  it('gives each model cap its own column, with the name of its model', () => {
    const columns = usageColumns([
      row('claude', [window('seven_day_opus', 10_080, 'model')]),
      row('claude', [window('seven_day_sonnet', 10_080, 'model')]),
    ]);

    // Before, both caps had one column with the name of the first model.
    expect(columns.map((column) => column.label)).toEqual([
      'seven_day_opus',
      'seven_day_sonnet',
    ]);
  });

  it('reserves one shared authentication-warning track', () => {
    expect(usageTracks(2, true)).toEqual({
      name: 1,
      badge: 2,
      firstBar: 3,
      tail: 5,
      count: 5,
    });
  });
});
