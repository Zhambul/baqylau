import type { FeedCount } from '../api/extension-views';
import type { ActorId } from '../app/domain-ids';
import type { ViewMode } from '../application/session-model';
import type { ShellFold } from '../sessions/shell-fold';
import type { Content, Entry } from './model';
import {
  presentEntry,
  presentShell,
  presentSkill,
  type ExtensionEntryType,
  type QuestionTextIndex,
  type SummaryKind,
  type VisibleEntryPresentation,
} from './presentation';

const CLAUDE_SKILL_PREFIX = 'Base directory for this skill: ';
const SKILL_ARGUMENTS_MARKER = '\nARGUMENTS:';

// A shell or skill combines several entries. Only a single entry can have a
// replacement view or a rewind action.
export type FeedItem = VisibleEntryPresentation & { readonly entry?: Entry };

// Entries are immutable. A weak key lets the browser release an old page.
const singleRows = new WeakMap<
  Entry,
  { readonly name: string | undefined; readonly item: FeedItem }
>();

type SummaryFragment = {
  readonly key: string;
  readonly verb: string;
  readonly count: number;
  readonly singular: string;
  readonly plural: string;
};

export type RunSummary = {
  readonly key: string;
  readonly open: boolean;
  readonly running: boolean;
  readonly bad: boolean;
  readonly anchor: number;
  readonly fragments: readonly SummaryFragment[];
  readonly linesAdded: number;
  readonly linesRemoved: number;
};

export type DensityUnit =
  | { readonly kind: 'summary'; readonly summary: RunSummary }
  | {
      readonly kind: 'item';
      readonly item: FeedItem;
      readonly extraClass: string;
      readonly defaultOpen: boolean;
    };

// Keep the same object in the keyed list while its display options are equal.
const displayedRows = new WeakMap<
  FeedItem,
  Extract<DensityUnit, { kind: 'item' }>
>();

function itemUnit(
  item: FeedItem,
  extraClass: string,
  defaultOpen: boolean,
): DensityUnit {
  const row = displayedRows.get(item);
  if (row?.extraClass === extraClass && row.defaultOpen === defaultOpen)
    return row;
  const next = { kind: 'item' as const, item, extraClass, defaultOpen };
  displayedRows.set(item, next);
  return next;
}

type Disposition = 'show' | 'hide' | 'dim' | 'fold';

const STANDARD_FOLD = new Set<SummaryKind>(['shell', 'file_read', 'monitor']);
const FOCUS_FOLD = new Set<SummaryKind>([
  'shell',
  'file_read',
  'background',
  'monitor',
  'file_edit',
  'file_write',
  'actor_assignment',
  'skill',
  'tool',
  'search',
  'network',
  'workspace',
]);

const COUNTER: Readonly<Partial<Record<SummaryKind, string>>> = {
  file_edit: 'file_change',
  file_write: 'file_change',
  file_read: 'file_read',
  actor_assignment: 'actor_assignment',
  skill: 'skill',
  tool: 'tool',
  search: 'tool',
  network: 'tool',
  workspace: 'tool',
  shell: 'shell',
  background: 'background',
  monitor: 'monitor',
  message: 'message',
};

type Vocabulary = {
  readonly key: string;
  readonly active: string;
  readonly done: string;
  readonly singular: string;
  readonly plural: string;
};

const FRAGMENTS: readonly Vocabulary[] = [
  {
    key: 'file_change',
    active: 'editing',
    done: 'edited',
    singular: 'file',
    plural: 'files',
  },
  {
    key: 'file_read',
    active: 'reading',
    done: 'read',
    singular: 'file',
    plural: 'files',
  },
  {
    key: 'actor_assignment',
    active: 'running',
    done: 'ran',
    singular: 'agent',
    plural: 'agents',
  },
  {
    key: 'skill',
    active: 'using',
    done: 'used',
    singular: 'skill',
    plural: 'skills',
  },
  {
    key: 'tool',
    active: 'using',
    done: 'used',
    singular: 'tool',
    plural: 'tools',
  },
  {
    key: 'shell',
    active: 'running',
    done: 'ran',
    singular: 'shell command',
    plural: 'shell commands',
  },
  {
    key: 'background',
    active: 'running',
    done: 'ran',
    singular: 'background job',
    plural: 'background jobs',
  },
  {
    key: 'monitor',
    active: 'watching',
    done: 'watched',
    singular: 'monitor',
    plural: 'monitors',
  },
  {
    key: 'message',
    active: 'sent',
    done: 'sent',
    singular: 'message',
    plural: 'messages',
  },
];

function suppressReplacedPrompts(entries: readonly Entry[]): readonly Entry[] {
  const replies = new Set<string>();
  return entries.filter((entry) => {
    if (
      entry.type !== 'message' ||
      entry.body.role !== 'user' ||
      entry.body.phase === 'synthetic' ||
      entry.body.replyTo === null
    )
      return true;
    if (replies.has(entry.body.replyTo)) return false;
    replies.add(entry.body.replyTo);
    return true;
  });
}

function suppressDuplicateCompactionFinishes(
  entries: readonly Entry[],
): readonly Entry[] {
  // Entries are newest first. Keep the newest finish, which is the hook row
  // with token counts, and drop older rollout boundaries until the matching
  // start. This also repairs sessions recorded before rollout boundaries were
  // classified as hook plumbing.
  const finishedActors = new Set<ActorId>();
  return entries.filter((entry) => {
    if (entry.type === 'compaction_started') {
      finishedActors.delete(entry.actorId);
      return true;
    }
    if (entry.type !== 'compaction_finished') return true;
    if (finishedActors.has(entry.actorId)) return false;
    finishedActors.add(entry.actorId);
    return true;
  });
}

function questionTextIndex(entries: readonly Entry[]): QuestionTextIndex {
  const index = new Map<string, Map<string, string>>();
  for (const entry of entries) {
    if (entry.type !== 'question_asked') continue;
    let questions = index.get(entry.body.attentionId);
    if (questions === undefined) {
      questions = new Map();
      index.set(entry.body.attentionId, questions);
    }
    for (const question of entry.body.questions)
      questions.set(question.questionId, question.question);
  }
  return index;
}

function legacyClaudeSkillOutput(
  entry: Entry,
): { readonly name: string; readonly output: Content } | null {
  if (
    entry.type !== 'message' ||
    entry.body.role !== 'system' ||
    entry.body.phase !== 'synthetic'
  )
    return null;
  const text = entry.body.content.text;
  const firstLineEnd = text.indexOf('\n');
  const firstLine = text.slice(
    0,
    firstLineEnd < 0 ? text.length : firstLineEnd,
  );
  if (!firstLine.startsWith(CLAUDE_SKILL_PREFIX)) return null;
  const directory = firstLine
    .slice(CLAUDE_SKILL_PREFIX.length)
    .trim()
    .replace(/\/$/, '');
  const marker = '/.claude/skills/';
  const markerAt = directory.lastIndexOf(marker);
  if (markerAt < 0) return null;
  const name = directory.slice(markerAt + marker.length);
  if (name.length === 0 || name.includes('/')) return null;
  const argumentsAt = text.lastIndexOf(SKILL_ARGUMENTS_MARKER);
  return {
    name,
    output: {
      ...entry.body.content,
      text: (argumentsAt < 0 ? text : text.slice(0, argumentsAt)).trimEnd(),
    },
  };
}

function legacySkillOutputs(entries: readonly Entry[]): {
  readonly bySkillId: ReadonlyMap<string, Content>;
  readonly messageIds: ReadonlySet<string>;
} {
  const bySkillId = new Map<string, Content>();
  const messageIds = new Set<string>();
  const claimedSkills = new Set<string>();
  entries.forEach((entry, index) => {
    const loaded = legacyClaudeSkillOutput(entry);
    if (loaded === null) return;
    const started = entries
      .slice(index + 1)
      .find(
        (candidate) =>
          candidate.type === 'skill_started' &&
          candidate.actorId === entry.actorId &&
          candidate.body.name === loaded.name &&
          !claimedSkills.has(candidate.body.skillId) &&
          (entry.turnId === null ||
            candidate.turnId === null ||
            candidate.turnId === entry.turnId),
      );
    if (started?.type !== 'skill_started') return;
    claimedSkills.add(started.body.skillId);
    bySkillId.set(started.body.skillId, loaded.output);
    messageIds.add(entry.entryId);
  });
  return { bySkillId, messageIds };
}

export function buildFeedItems(
  entries: readonly Entry[],
  actors: ReadonlyMap<ActorId, string>,
  shells: readonly ShellFold[],
  supportsReadableCompactionContext = false,
): readonly FeedItem[] {
  const shellById = new Map(shells.map((shell) => [shell.shellId, shell]));
  const skillFinishedById = new Map(
    entries.flatMap((entry) =>
      entry.type === 'skill_finished'
        ? ([[entry.body.skillId, entry]] as const)
        : [],
    ),
  );
  const legacySkills = legacySkillOutputs(entries);
  const questions = questionTextIndex(entries);
  const items: FeedItem[] = [];
  for (const entry of suppressDuplicateCompactionFinishes(
    suppressReplacedPrompts(entries),
  )) {
    if (legacySkills.messageIds.has(entry.entryId)) continue;
    if (entry.type === 'shell_started') {
      const fold = shellById.get(entry.body.shellId);
      if (fold !== undefined) items.push(presentShell(fold));
      continue;
    }
    if (entry.type === 'skill_finished') continue;
    if (entry.type === 'skill_started') {
      items.push(
        presentSkill(
          entry,
          skillFinishedById.get(entry.body.skillId),
          legacySkills.bySkillId.get(entry.body.skillId) ??
            skillFinishedById.get(entry.body.skillId)?.body.result ??
            null,
        ),
      );
      continue;
    }
    // An older page can supply question text. The harness can change which
    // compaction details are visible. Always check those two kinds again.
    const name = actors.get(entry.actorId);
    const saved = singleRows.get(entry);
    if (saved !== undefined && saved.name === name) {
      items.push(saved.item);
      continue;
    }
    const presentation = presentEntry(
      entry,
      actors,
      questions,
      supportsReadableCompactionContext,
    );
    if (presentation.kind === 'hidden') continue;
    const item = { ...presentation, entry };
    if (
      entry.type !== 'question_answered' &&
      entry.type !== 'compaction_finished'
    )
      singleRows.set(entry, { name, item });
    items.push(item);
  }
  return items;
}

/** A package folds the rows of an entry type only when it names them for the run summary. */
function folds(
  item: FeedItem,
  folded: ReadonlySet<SummaryKind>,
  counted: ReadonlySet<string>,
): boolean {
  if (item.extensionEntry !== null)
    return counted.has(extensionKey(item.extensionEntry));
  return folded.has(item.summaryKind);
}

function isStopHook(item: FeedItem): boolean {
  return (
    item.conversationKind === 'system' &&
    item.kind === 'message' &&
    item.body.kind === 'content' &&
    /^<hook_prompt\s+[^>]*\bhook_run_id=["']stop:/.test(item.body.content.text)
  );
}

function focusReplies(items: readonly FeedItem[]): ReadonlySet<FeedItem> {
  const replies = new Set<FeedItem>();
  let reply: FeedItem | undefined;
  let afterStop = false;
  // Read from oldest to newest. A Stop hook can request more work after
  // the final answer. Keep that answer until the next user prompt.
  for (let index = items.length - 1; index >= 0; index -= 1) {
    const item = items[index];
    if (item === undefined) continue;
    if (item.conversationKind === 'prompt') {
      if (reply !== undefined) replies.add(reply);
      reply = undefined;
      afterStop = false;
    } else if (item.conversationKind === 'message' && !afterStop) {
      reply = item;
    } else if (
      reply?.final &&
      reply.turnId === item.turnId &&
      isStopHook(item)
    ) {
      afterStop = true;
    }
  }
  if (reply !== undefined) replies.add(reply);
  return replies;
}

function isAssistantUpdate(item: FeedItem): boolean {
  const entry = item.entry;
  return (
    entry?.type === 'message' &&
    entry.body.role === 'assistant' &&
    entry.body.phase === 'intermediate'
  );
}

function dispositions(
  items: readonly FeedItem[],
  mode: ViewMode,
  busy: boolean,
  counted: ReadonlySet<string>,
): readonly Disposition[] {
  const folded = mode === 'focus' ? FOCUS_FOLD : STANDARD_FOLD;
  const replies = mode === 'focus' ? focusReplies(items) : null;
  let inNewestTurn = true;
  return items.map((item) => {
    if (item.group === 'messages') {
      if (item.conversationKind === 'prompt') {
        inNewestTurn = false;
        return 'show';
      }
      if (item.conversationKind === 'system') return 'hide';
      if (replies !== null && item.conversationKind === 'message') {
        if (replies.has(item)) return busy && inNewestTurn ? 'dim' : 'show';
        return isAssistantUpdate(item) ? 'fold' : 'hide';
      }
      return 'show';
    }
    return folds(item, folded, counted) ? 'fold' : 'show';
  });
}

function extensionKey(entry: ExtensionEntryType): string {
  return `extension:${entry.owner}:${entry.entryType}`;
}

/** A package's nouns for its rows, after the host's own fragments. */
function feedVocabulary(count: FeedCount): Vocabulary {
  return {
    key: extensionKey({
      owner: count.extension_id,
      entryType: count.entry_type,
    }),
    active: count.active,
    done: count.done,
    singular: count.singular,
    plural: count.plural,
  };
}

function runFragments(
  members: readonly FeedItem[],
  running: boolean,
  feedCounts: readonly FeedCount[],
): readonly SummaryFragment[] {
  const counts = new Map<string, number>();
  const assignments = new Set<string>();
  for (const member of members) {
    const counter =
      member.extensionEntry === null
        ? COUNTER[member.summaryKind]
        : extensionKey(member.extensionEntry);
    if (counter === undefined) continue;
    if (counter === 'actor_assignment' && member.assignmentId !== null) {
      assignments.add(member.assignmentId);
      continue;
    }
    counts.set(counter, (counts.get(counter) ?? 0) + 1);
  }
  if (assignments.size > 0) counts.set('actor_assignment', assignments.size);
  const fragments: SummaryFragment[] = [];
  for (const vocabulary of [...FRAGMENTS, ...feedCounts.map(feedVocabulary)]) {
    const count = counts.get(vocabulary.key) ?? 0;
    if (count === 0) continue;
    let verb = running ? vocabulary.active : vocabulary.done;
    if (fragments.length === 0)
      verb = `${verb.slice(0, 1).toUpperCase()}${verb.slice(1)}`;
    fragments.push({
      key: vocabulary.key,
      verb,
      count,
      singular: vocabulary.singular,
      plural: vocabulary.plural,
    });
  }
  return fragments;
}

function isRunDisposition(disposition: Disposition): boolean {
  return disposition !== 'show';
}

export function planDensity(
  items: readonly FeedItem[],
  mode: ViewMode,
  busy: boolean,
  openRuns: ReadonlySet<string>,
  feedCounts: readonly FeedCount[] = [],
): readonly DensityUnit[] {
  if (mode === 'verbose') return items.map((item) => itemUnit(item, '', true));
  const counted = new Set(feedCounts.map((count) => feedVocabulary(count).key));
  const disposition = dispositions(items, mode, busy, counted);

  const summaryAt = new Map<number, RunSummary>();
  const openMember = new Set<number>();
  const lastOpenMember = new Set<number>();
  let index = 0;
  while (index < items.length) {
    if (!isRunDisposition(disposition[index] ?? 'show')) {
      index += 1;
      continue;
    }
    const start = index;
    const members: FeedItem[] = [];
    let lastMember = start;
    while (
      index < items.length &&
      isRunDisposition(disposition[index] ?? 'show')
    ) {
      const item = items[index];
      if (item !== undefined && disposition[index] === 'fold') {
        members.push(item);
        lastMember = index;
      } else if (
        item !== undefined &&
        disposition[index] === 'dim' &&
        isAssistantUpdate(item)
      ) {
        // The live update stays visible when the list closes.
        lastMember = index;
      }
      index += 1;
    }
    // Keep the run open when a new reply moves an earlier update into it.
    // Only actions have a status and a start time.
    const actions = members.filter((member) => member.kind !== 'message');
    const oldest = actions.at(-1) ?? members.at(-1);
    if (oldest === undefined) continue;
    const key = oldest.key;
    const open = openRuns.has(key);
    const running =
      start === 0 && busy && actions.some((action) => action.state === null);
    const summary: RunSummary = {
      key,
      open,
      running,
      bad: actions.some(
        (action) => action.state === 'failed' || action.state === 'cancelled',
      ),
      anchor: running
        ? Math.min(...actions.map((action) => action.occurredAt))
        : 0,
      fragments: runFragments(members, running, feedCounts),
      linesAdded: members.reduce(
        (total, member) => total + member.linesAdded,
        0,
      ),
      linesRemoved: members.reduce(
        (total, member) => total + member.linesRemoved,
        0,
      ),
    };
    summaryAt.set(start, summary);
    if (open) {
      for (let position = start; position <= lastMember; position += 1)
        if (disposition[position] !== 'hide') openMember.add(position);
      lastOpenMember.add(lastMember);
    }
  }

  const units: DensityUnit[] = [];
  items.forEach((item, position) => {
    const summary = summaryAt.get(position);
    if (summary !== undefined) units.push({ kind: 'summary', summary });
    const current = disposition[position] ?? 'show';
    const visible =
      current === 'show' ||
      current === 'dim' ||
      (current === 'fold' && openMember.has(position));
    if (!visible) return;
    const classes = [
      current === 'dim' ? 'vdim' : '',
      openMember.has(position) ? 'vrun' : '',
      lastOpenMember.has(position) ? 'vrun-last' : '',
    ].filter((value) => value.length > 0);
    units.push(itemUnit(item, classes.join(' '), false));
  });
  return units;
}

export function visibleDensityCount(units: readonly DensityUnit[]): number {
  return units.length;
}
