import type { Launch } from '../new-session/launch.svelte';
import type { SessionSnapshot } from './model';
import { lastActiveAt } from './model';

const ARCHIVE_SECONDS = 3 * 24 * 60 * 60;

export type SessionGroup = {
  readonly projectDirectory: string;
  readonly count: number;
  readonly launches: readonly Launch[];
  readonly active: readonly SessionSnapshot[];
  readonly parked: readonly SessionSnapshot[];
  readonly archived: readonly SessionSnapshot[];
};

function orderKey(snapshot: SessionSnapshot): number {
  return snapshot.session.startedAt ?? lastActiveAt(snapshot);
}

function isHidden(
  directory: string,
  sessions: readonly SessionSnapshot[],
  hiddenDirectories: ReadonlyMap<string, number>,
): boolean {
  const hiddenAt = hiddenDirectories.get(directory);
  if (hiddenAt === undefined) {
    return false;
  }
  return !sessions.some(
    (snapshot) => snapshot.live || (snapshot.session.startedAt ?? 0) > hiddenAt,
  );
}

export function groupSessions(
  sessions: readonly SessionSnapshot[],
  hiddenDirectories: ReadonlyMap<string, number>,
  now = Date.now() / 1_000,
  launches: readonly Launch[] = [],
): readonly SessionGroup[] {
  const byDirectory = new Map<string, SessionSnapshot[]>();
  for (const snapshot of sessions) {
    const directory = snapshot.projectDirectory;
    const group = byDirectory.get(directory) ?? [];
    group.push(snapshot);
    byDirectory.set(directory, group);
  }

  const pending = new Map<string, Launch[]>();
  for (const launch of launches) {
    const directory =
      sessions.find((row) => row.session.workingDirectory === launch.directory)
        ?.projectDirectory ?? launch.directory;
    if (!byDirectory.has(directory)) byDirectory.set(directory, []);
    const group = pending.get(directory) ?? [];
    group.push(launch);
    pending.set(directory, group);
  }

  function latest(directory: string, rows: SessionSnapshot[]): number {
    return Math.max(
      ...rows.map(orderKey),
      ...(pending.get(directory) ?? []).map(
        (launch) => launch.startedAt / 1000,
      ),
    );
  }

  return [...byDirectory.entries()]
    .sort(([a, first], [b, second]) => latest(b, second) - latest(a, first))
    .filter(
      ([directory, group]) =>
        pending.has(directory) ||
        !isHidden(directory, group, hiddenDirectories),
    )
    .map(([projectDirectory, group]) => {
      const active = group.filter((snapshot) => snapshot.live);
      const inactive = group.filter((snapshot) => !snapshot.live);
      const launching = pending.get(projectDirectory) ?? [];
      return {
        projectDirectory,
        launches: launching,
        count: group.length + launching.length,
        active,
        parked: inactive.filter(
          (snapshot) => now - lastActiveAt(snapshot) <= ARCHIVE_SECONDS,
        ),
        archived: inactive.filter(
          (snapshot) => now - lastActiveAt(snapshot) > ARCHIVE_SECONDS,
        ),
      };
    });
}
