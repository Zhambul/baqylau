import type { InsightUsage } from './model';

const usd = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
});
const integer = new Intl.NumberFormat('en-US');

export function tokenCount(count: number): string {
  return integer.format(count);
}

export function cost(usage: InsightUsage): string {
  const value = usage.costInUsd;
  if (value === null) return '—';
  const amount = value > 0 && value < 0.005 ? '<$0.01' : usd.format(value);
  return usage.estimatedCostInUsd > 0 ? '≈' + amount : amount;
}

export function costLabel(usage: InsightUsage): string {
  return usage.costInUsd !== null && usage.unpricedTokenCount > 0
    ? 'partial cost'
    : 'cost';
}

export function costNote(usage: InsightUsage): string {
  const notes = [];
  if (usage.estimatedCostInUsd > 0)
    notes.push(
      '≈ marks an estimate. It uses standard API rates for the last model each agent used.',
    );
  if (usage.unpricedTokenCount > 0)
    notes.push(
      `No price for ${tokenCount(usage.unpricedTokenCount)} token${usage.unpricedTokenCount === 1 ? '' : 's'}.`,
    );
  else if (usage.costInUsd === null) notes.push('No cost data.');
  return notes.join(' ');
}
