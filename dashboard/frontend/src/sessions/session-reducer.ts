import type { ActorId } from '../app/domain-ids';
import type { Entry } from '../entries/model';
import type { Actor } from './model';

// Live rows keep the feed at this size, or at the size that older pages that
// the user asked for gave it. The user can read a pushed-out row again.
const MAXIMUM_FEED_ENTRIES = 3000;

export function mergeActors(
  current: readonly Actor[],
  changed: readonly Actor[],
): readonly Actor[] {
  if (changed.length === 0) return current;
  const replacements = new Map(changed.map((actor) => [actor.actorId, actor]));
  const merged = current.map((actor) => {
    const next = replacements.get(actor.actorId);
    if (next === undefined) return actor;
    // A change to token counts or status does not change the shell rows.
    const ids = actor.background.runningShellIds;
    const updated = next.background.runningShellIds;
    if (ids.length !== updated.length || ids.some((id, i) => id !== updated[i]))
      return next;
    return {
      ...next,
      background: { ...next.background, runningShellIds: ids },
    };
  });
  const known = new Set(current.map((actor) => actor.actorId));
  return [...merged, ...changed.filter((actor) => !known.has(actor.actorId))];
}

export function entriesForActor(
  entries: readonly Entry[],
  actorId: ActorId,
): readonly Entry[] {
  return entries.filter(
    (entry) =>
      entry.actorId === actorId ||
      (entry.parentActorId === actorId &&
        (entry.type === 'assignment_started' ||
          entry.type === 'assignment_finished')),
  );
}

/**
 * Newest first by the fact that each row belongs to, then by the row. A row that
 * a projector wrote late, or a rebuild wrote again, shows at its fact.
 */
function newestFirst(left: Entry, right: Entry): number {
  return right.commitCursor - left.commitCursor || right.cursor - left.cursor;
}

function uniqueEntries(entries: readonly Entry[]): readonly Entry[] {
  const seen = new Set<string>();
  return entries.filter((entry) => {
    if (seen.has(entry.entryId)) return false;
    seen.add(entry.entryId);
    return true;
  });
}

export function initialEntriesNewestFirst(
  oldestFirst: readonly Entry[],
): readonly Entry[] {
  return uniqueEntries([...oldestFirst].sort(newestFirst)).slice(
    0,
    MAXIMUM_FEED_ENTRIES,
  );
}

export function prependLiveEntries(
  currentNewestFirst: readonly Entry[],
  liveOldestFirst: readonly Entry[],
): readonly Entry[] {
  const merged = mergeEntries(currentNewestFirst, liveOldestFirst);
  const limit = Math.max(MAXIMUM_FEED_ENTRIES, currentNewestFirst.length);
  return merged.length > limit ? merged.slice(0, limit) : merged;
}

/** The rows of the feed before a change that the feed after it does not have. */
export function pushedOutEntries(
  before: readonly Entry[],
  after: readonly Entry[],
): readonly Entry[] {
  if (before === after || after.length < MAXIMUM_FEED_ENTRIES) return [];
  const kept = new Set(after.map((entry) => entry.entryId));
  return before.filter((entry) => !kept.has(entry.entryId));
}

export function mergeEntries(
  currentNewestFirst: readonly Entry[],
  incoming: readonly Entry[],
): readonly Entry[] {
  if (incoming.length === 0) return currentNewestFirst;
  const known = new Set(currentNewestFirst.map((entry) => entry.entryId));
  const added = incoming.filter((entry) => !known.has(entry.entryId));
  if (added.length === 0) return currentNewestFirst;
  // Only the new rows can contain duplicates. Keep the newest copy.
  const rows = uniqueEntries(added.reverse().sort(newestFirst));
  return [...rows, ...currentNewestFirst].sort(newestFirst);
}
