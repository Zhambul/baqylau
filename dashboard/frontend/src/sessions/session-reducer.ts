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
  const merged = current.map(
    (actor) => replacements.get(actor.actorId) ?? actor,
  );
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
  const known = new Set(currentNewestFirst.map((entry) => entry.entryId));
  const incoming = liveOldestFirst
    .filter((entry) => !known.has(entry.entryId))
    .reverse();
  return uniqueEntries(
    [...incoming, ...currentNewestFirst].sort(newestFirst),
  ).slice(0, Math.max(MAXIMUM_FEED_ENTRIES, currentNewestFirst.length));
}

/** The rows of the feed before a change that the feed after it does not have. */
export function pushedOutEntries(
  before: readonly Entry[],
  after: readonly Entry[],
): readonly Entry[] {
  const kept = new Set(after.map((entry) => entry.entryId));
  return before.filter((entry) => !kept.has(entry.entryId));
}

export function appendOlderEntries(
  currentNewestFirst: readonly Entry[],
  olderOldestFirst: readonly Entry[],
): readonly Entry[] {
  const known = new Set(currentNewestFirst.map((entry) => entry.entryId));
  const older = olderOldestFirst
    .filter((entry) => !known.has(entry.entryId))
    .reverse();
  return uniqueEntries([...currentNewestFirst, ...older].sort(newestFirst));
}
