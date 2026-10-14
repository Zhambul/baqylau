import type { Entry } from '../entries/model';

export type QueuedPrompt = {
  readonly requestId: string;
  readonly text: string;
};

export function deliveredPrompt(entry: Entry): string | null {
  return entry.type === 'message' &&
    entry.body.role === 'user' &&
    entry.body.phase === 'prompt'
    ? entry.body.content.text.trim()
    : null;
}

export function promptMatches(delivered: string, sent: string): boolean {
  return sent.length > 0 && delivered.endsWith(sent);
}

/**
 * The index of the oldest prompt, in a list that has the newest prompt first,
 * that the delivered text ends with; -1 when no prompt matches.
 */
export function oldestPromptMatch(
  newestFirst: readonly { readonly text: string }[],
  delivered: string,
): number {
  for (let index = newestFirst.length - 1; index >= 0; index -= 1)
    if (promptMatches(delivered, newestFirst[index]?.text ?? '')) return index;
  return -1;
}

export function restoredPromptIsQueued(
  restored: string,
  queued: readonly string[],
): boolean {
  const text = restored.trim();
  return queued.some((prompt) => promptMatches(text, prompt.trim()));
}

export function mergeQueuedPrompts(
  persisted: readonly QueuedPrompt[],
  optimistic: readonly QueuedPrompt[],
): readonly QueuedPrompt[] {
  const persistedIds = new Set(persisted.map((item) => item.requestId));
  return [
    ...persisted,
    ...optimistic.filter((item) => !persistedIds.has(item.requestId)),
  ];
}
