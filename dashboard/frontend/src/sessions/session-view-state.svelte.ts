import { socketAvailable } from '../api/live-source';
import { SvelteMap, SvelteSet } from 'svelte/reactivity';

import type {
  OptimisticAction,
  TelemetryFields,
} from '../api/browser-telemetry';
import { interrupt } from '../api/controls';
import { readEntryPage } from '../api/entries';
import { readHarnessCatalog } from '../api/harnesses';
import { readSessionApplication } from '../api/session-application';
import {
  saveNotificationsMuted,
  saveTasksHidden,
  saveViewMode,
} from '../api/session-preferences';
import { readSession } from '../api/session-data';
import { SessionStream } from '../api/session-stream';
import type { SessionStreamDelta } from '../api/stream-decoder';
import type { AppState, LoadState } from '../app/app-state.svelte';
import { AttachmentTrayState } from '../attachments/attachment-tray.svelte';
import type {
  ActorId,
  ClientId,
  RequestId,
  SessionId,
} from '../app/domain-ids';
import type {
  SessionApplication,
  ViewMode,
} from '../application/session-model';
import type { Entry } from '../entries/model';
import type { StandardControlOutcome } from '../controls/model';
import { pendingAttention } from '../entries/attention';
import {
  buildFeedItems,
  planDensity,
  visibleDensityCount,
} from '../entries/feed-model';
import type {
  HarnessCatalog,
  HarnessDescription,
  SessionCapabilities,
} from '../harnesses/model';
import { OptimisticActionTracker } from '../shared/browser/optimistic-action';
import { reportClientFailure } from '../shared/browser/optimistic-action';
import { newRequestId } from '../shared/browser/identity';
import { StreamRecovery } from '../shared/browser/stream-recovery';
import { sortedChildActors } from './agent-presentation';
import {
  entriesForActor,
  initialEntriesNewestFirst,
  mergeActors,
  mergeEntries,
  prependLiveEntries,
  pushedOutEntries,
} from './session-reducer';
import type { Actor, Session, SessionSnapshot } from './model';
import {
  deliveredPrompt,
  mergeQueuedPrompts,
  oldestPromptMatch,
  promptMatches,
  restoredPromptIsQueued,
} from './optimistic-prompts';
import {
  foldShellEntries,
  jobFolds,
  monitorFolds,
  runningShellRows,
} from './shell-fold';

const HISTORY_FETCH = 40;
const HISTORY_REQUEST_LIMIT = 400;
const HISTORY_REQUEST_TRIES = 6;
const FEED_FILL_MINIMUM = 15;
const NO_SHELLS: readonly string[] = [];
const BUSY_STATUSES = new Set([
  'thinking',
  'working',
  'executing',
  'awaiting_background',
]);

const NO_CAPABILITIES: SessionCapabilities = {
  send: false,
  interrupt: false,
  background: false,
  close: false,
  rename: false,
  autoname: false,
  rewind: false,
  compact: false,
  model: false,
  effort: false,
  answer: false,
  plan: false,
};

export type PendingPrompt = {
  readonly requestId: RequestId;
  readonly text: string;
  readonly confirmed: boolean;
  readonly tracker: OptimisticActionTracker;
};

export type PendingQueuedPrompt = {
  readonly requestId: RequestId;
  readonly text: string;
};

function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function cancelled(signal: AbortSignal): boolean {
  return signal.aborted;
}

function highestRow(
  highest: number | null,
  entries: readonly Entry[],
): number | null {
  return entries.reduce<number | null>(
    (row, entry) => Math.max(row ?? 0, entry.cursor),
    highest,
  );
}

export class SessionViewState {
  private stream: SessionStream | null = null;
  private resumedAt: number | null = null;
  private streamSignal: AbortSignal | null = null;
  private applicationRequest = 0;
  private backgroundReads = new AbortController();
  // The history view that the loaded rows belong to; null until a reset names one.
  private viewRevision: number | null = null;
  // The highest entry row of the first page and of the stream, from all rows
  // before the actor filter. The stream starts after it. An older page does
  // not change it: a late row of an old fact can have a high row, and the
  // stream must send the late rows below that row.
  private entryCursor: number | null = null;
  // The canonical cursor of the first entry page while the view does not
  // have that page. The next read of older rows reads it.
  private firstPageAt: number | null = null;
  // The request ids that the server queue showed. From then on, the server
  // queue owns the queued prompt, also when the harness gives it back.
  private readonly serverQueuedRequests = new SvelteSet<string>();
  private readonly streamRecovery = new StreamRecovery(() => {
    const signal = this.streamSignal;
    if (signal === null || signal.aborted) return;
    this.connect(this.cursor, signal, this.canRefreshFeed());
  });
  // A failed snapshot read waits, then reads the snapshot again. The stream
  // does not start without the snapshot cursor: from cursor 0 it sends each
  // entry of the session again.
  private readonly snapshotRecovery = new StreamRecovery(() => {
    const signal = this.streamSignal;
    if (signal === null || signal.aborted) return;
    void this.initialize(signal);
  });
  private readonly pendingActions = new SvelteMap<
    string,
    OptimisticActionTracker
  >();
  readonly sessionId: SessionId;
  readonly actorId: ActorId | undefined;
  readonly clientId: ClientId;
  private readonly appState: AppState;

  // Each update replaces the snapshot. The feed only needs actor names and
  // running shell IDs, so a change in usage can update the header alone.
  session = $state.raw<Session | null>(null);
  actors = $state.raw<readonly Actor[]>([]);
  private readonly actorNames = new SvelteMap<ActorId, string>();
  private readonly runningShellIds = $derived(
    this.scopedActor?.background.runningShellIds ?? NO_SHELLS,
  );
  live = $state<boolean | null>(null);
  get repository(): SessionSnapshot['repository'] {
    return this.session === null
      ? null
      : this.appState.badges.get(this.session.workingDirectory);
  }
  entries = $state.raw<readonly Entry[]>([]);
  cursor = $state(0);
  oldestCursor = $state<number | null>(null);
  loadState = $state<LoadState>('idle');
  loadFailure = $state<string | null>(null);
  application = $state.raw<SessionApplication | null>(null);
  applicationState = $state<LoadState>('idle');
  applicationFailure = $state<string | null>(null);
  harness = $state.raw<HarnessDescription | null>(null);
  catalog = $state.raw<HarnessCatalog | null>(null);
  catalogState = $state<LoadState>('idle');
  catalogFailure = $state<string | null>(null);
  capabilities = $state<SessionCapabilities | null>(null);
  streamState = $state<LoadState | 'paused'>('idle');
  streamFailure = $state<string | null>(null);
  loadingOlder = $state(false);
  olderFailure = $state<string | null>(null);
  closeFromKeyboard: (() => void) | null = null;
  composerFocusSequence = $state(0);
  localDraftSequence = 0;
  composerOverride = $state<{
    readonly sequence: number;
    readonly text: string;
  } | null>(null);
  rewindPicking = $state(false);
  dismissMenusSequence = $state(0);
  launchPrompt = $state('');
  launchDraft = '';
  pendingPrompts = $state<readonly PendingPrompt[]>([]);
  pendingQueuedPrompts = $state<readonly PendingQueuedPrompt[]>([]);
  // Live rows can push the start row of a running shell out of the feed. The
  // jobs tab, the monitors tab and the running slots know a shell only from
  // its start row, so the view keeps these rows, newest first.
  pushedShellRows = $state.raw<readonly Entry[]>([]);
  // Input that the person did not send yet. A tab switch ends the composer
  // and the plan card, so this input stays in the view.
  composerDraft = $state('');
  composerSending = $state(false);
  draftAnswerId: string | null = null;
  readonly attachmentTray = new AttachmentTrayState();
  planFeedback = $state<{
    readonly attentionId: string;
    readonly text: string;
  } | null>(null);

  readonly shellFolds = $derived(
    foldShellEntries(
      this.pushedShellRows.length === 0
        ? this.entries
        : [...this.entries, ...this.pushedShellRows],
      this.runningShellIds,
    ),
  );
  readonly monitors = $derived(monitorFolds(this.shellFolds));
  readonly jobs = $derived(jobFolds(this.shellFolds));
  readonly attention = $derived(pendingAttention(this.entries));
  readonly feedItems = $derived(
    buildFeedItems(
      this.entries,
      this.actorNames,
      this.shellFolds,
      this.harness?.supportsReadableCompactionContext ?? false,
    ),
  );
  readonly viewMode = $derived(
    this.application?.preferences.viewMode ?? 'focus',
  );
  readonly busy = $derived(BUSY_STATUSES.has(this.scopedActor?.status ?? ''));
  readonly collapsedFeed = $derived(
    planDensity(this.feedItems, this.viewMode, this.busy, new SvelteSet()),
  );
  readonly visibleFeedCount = $derived(visibleDensityCount(this.collapsedFeed));
  constructor(
    sessionId: SessionId,
    actorId: ActorId | undefined,
    appState: AppState,
  ) {
    this.sessionId = sessionId;
    this.actorId = actorId;
    this.appState = appState;
    this.clientId = appState.clientId;
  }

  get scopedActorId(): ActorId | null {
    return this.actorId ?? this.session?.leadActorId ?? null;
  }

  get uploadLimit(): number | null {
    return this.appState.application?.preferences.limits.uploadBytes ?? null;
  }

  get hasUnsentInput(): boolean {
    // On other tabs the message box is absent. Check the saved draft as
    // well, but ignore a save from before the last local edit or send.
    if (this.application === null) return true;
    const saved = this.application.composer.draft;
    const question = this.attention.question?.body.attentionId;
    const answers = this.application.dialog.draft;
    return (
      this.composerSending ||
      this.composerDraft.length > 0 ||
      this.launchDraft.length > 0 ||
      this.composerOverride !== null ||
      this.attachmentTray.items.length > 0 ||
      (saved !== null &&
        saved.sequence > this.localDraftSequence &&
        saved.text.length > 0) ||
      (this.planFeedback !== null &&
        this.planFeedback.attentionId ===
          this.attention.plan?.body.attentionId &&
        this.planFeedback.text.length > 0) ||
      this.draftAnswerId === question ||
      (answers !== null &&
        answers.attentionId === question &&
        answers.answers.some(
          (answer) => answer.selected.length > 0 || answer.other.length > 0,
        ))
    );
  }

  get scopedActor(): Actor | null {
    return (
      this.actors.find((actor) => actor.actorId === this.scopedActorId) ?? null
    );
  }

  get leadActor(): Actor | null {
    return (
      this.actors.find(
        (actor) => actor.actorId === this.session?.leadActorId,
      ) ?? null
    );
  }

  get childActors(): readonly Actor[] {
    return sortedChildActors(
      this.actors.filter(
        (actor) => actor.actorId !== this.session?.leadActorId,
      ),
    );
  }

  async initialize(signal: AbortSignal): Promise<void> {
    if (this.streamSignal !== signal) {
      this.streamSignal = signal;
      signal.addEventListener(
        'abort',
        () => {
          this.destroy();
        },
        { once: true },
      );
    }
    this.loadState = 'loading';
    this.loadFailure = null;
    // The list has enough data to show the header and enable typing.
    // Only a fresh snapshot can supply the cursor for history and live data.
    if (this.session === null) {
      const listed = this.appState.sessions.find(
        (row) => row.session.sessionId === this.sessionId,
      );
      if (listed) this.applySnapshot(listed);
    }
    let snapshot: Awaited<ReturnType<typeof readSession>>;
    try {
      snapshot = await readSession(
        this.sessionId,
        signal,
        HISTORY_FETCH,
        this.actorId,
      );
    } catch (error) {
      if (cancelled(signal)) return;
      this.loadState = 'failed';
      this.loadFailure = message(error);
      this.snapshotRecovery.disconnected();
      return;
    }
    if (cancelled(signal)) return;
    this.snapshotRecovery.opened();
    this.applySnapshot(snapshot);
    this.cursor = snapshot.cursor;
    const background = this.backgroundReads.signal;
    void this.appState.badges.refresh(snapshot.session);
    this.applicationState = 'loading';
    if (!socketAvailable()) void this.loadApplication(background);
    void this.loadCatalogAndCapabilities(background);

    this.firstPageAt = snapshot.cursor;
    try {
      const page =
        snapshot.firstPage ??
        (await readEntryPage(this.sessionId, {
          actorId: this.scopedActorId,
          includeShellResults: this.viewMode === 'verbose',
          at: snapshot.cursor,
          limit: HISTORY_FETCH,
          signal,
        }));
      if (cancelled(signal)) return;
      const actorId = this.scopedActorId;
      const entries =
        actorId === null ? page.items : entriesForActor(page.items, actorId);
      this.firstPageAt = null;
      this.entries = initialEntriesNewestFirst(entries);
      this.markFirstPaint(snapshot.cursor, entries);
      if (
        this.launchPrompt &&
        entries.some((entry) => deliveredPrompt(entry) !== null)
      )
        this.launchPrompt = '';
      this.oldestCursor = page.hasMore ? page.oldestCursor : null;
      this.entryCursor = page.entryCursor ?? highestRow(null, page.items);
    } catch (error) {
      if (cancelled(signal)) return;
      this.loadFailure = message(error);
      // The feed shows this failure with a retry, which reads the first page.
      this.olderFailure = this.loadFailure;
    }

    this.loadState = this.loadFailure === null ? 'ready' : 'failed';
    this.connect(snapshot.cursor, signal);
    await this.loadRunningShellStarts(background);
  }

  destroy(): void {
    this.backgroundReads.abort();
    this.streamRecovery.destroy();
    this.snapshotRecovery.destroy();
    this.attachmentTray.clear();
    this.streamSignal = null;
    this.stream?.close();
    this.stream = null;
    for (const prompt of this.pendingPrompts) prompt.tracker.cancel();
    for (const tracker of this.pendingActions.values()) tracker.cancel();
    this.pendingActions.clear();
    this.pendingPrompts = [];
    this.pendingQueuedPrompts = [];
  }

  async loadOlder(want = HISTORY_FETCH): Promise<void> {
    const signal = this.backgroundReads.signal;
    // Without the first page, read it at the snapshot cursor.
    let position: { at: number } | { before: number } | null =
      this.firstPageAt !== null
        ? { at: this.firstPageAt }
        : this.oldestCursor !== null
          ? { before: this.oldestCursor }
          : null;
    if (this.loadingOlder || position === null || cancelled(signal)) return;
    this.loadingOlder = true;
    this.olderFailure = null;
    const startedVisible = this.visibleFeedCount;
    let requestSize = HISTORY_FETCH;
    let tries = 0;
    let gained = 0;
    try {
      // The try limit only ends a call that shows new rows. A call that adds
      // nothing visible, for example in the feed of one agent, leaves the
      // sentinel in view, and the browser does not call the observer again.
      while (tries < HISTORY_REQUEST_TRIES || gained === 0) {
        const page = await readEntryPage(this.sessionId, {
          actorId: this.scopedActorId,
          includeShellResults: this.viewMode === 'verbose',
          ...position,
          limit: requestSize,
          signal,
        });
        if (cancelled(signal)) return;
        if ('at' in position) {
          // As after a first page in initialize, the stream starts after its rows.
          this.firstPageAt = null;
          this.entryCursor = highestRow(this.entryCursor, page.items);
          if (page.entryCursor !== undefined)
            this.entryCursor = Math.max(
              this.entryCursor ?? 0,
              page.entryCursor,
            );
        }
        const actorId = this.scopedActorId;
        const entries =
          actorId === null ? page.items : entriesForActor(page.items, actorId);
        this.entries = mergeEntries(this.entries, entries);
        tries += 1;
        gained = this.visibleFeedCount - startedVisible;
        if (!page.hasMore) {
          this.oldestCursor = null;
          break;
        }
        this.oldestCursor = page.oldestCursor;
        position = { before: page.oldestCursor };
        if (gained >= want) break;
        const blocksPerVisible =
          gained > 0 ? requestSize / gained : HISTORY_REQUEST_LIMIT;
        requestSize = Math.max(
          HISTORY_FETCH,
          Math.min(
            Math.ceil((want - gained) * blocksPerVisible),
            HISTORY_REQUEST_LIMIT,
          ),
        );
      }
    } catch (error) {
      if (!cancelled(signal)) this.olderFailure = message(error);
    } finally {
      if (!cancelled(signal)) this.loadingOlder = false;
    }
  }

  // The jobs tab, the monitors tab and the running slots know a shell only
  // from its start row. A long command can push its start row out of the
  // first page, so read older pages until each running shell has its start
  // row, in a limited number of requests.
  // A read of older rows from the feed can run at the same time; the merge
  // drops a row that is already there.
  private async loadRunningShellStarts(signal: AbortSignal): Promise<void> {
    try {
      for (
        let tries = 0;
        this.oldestCursor !== null &&
        tries < HISTORY_REQUEST_TRIES &&
        this.runningShellStartMissing();
        tries += 1
      ) {
        const page = await readEntryPage(this.sessionId, {
          actorId: this.scopedActorId,
          includeShellResults: this.viewMode === 'verbose',
          before: this.oldestCursor,
          limit: HISTORY_REQUEST_LIMIT,
          signal,
        });
        if (cancelled(signal)) return;
        const actorId = this.scopedActorId;
        const entries =
          actorId === null ? page.items : entriesForActor(page.items, actorId);
        this.entries = mergeEntries(this.entries, entries);
        this.oldestCursor = page.hasMore ? page.oldestCursor : null;
      }
    } catch (error) {
      if (!cancelled(signal)) this.olderFailure = message(error);
    }
  }

  private runningShellStartMissing(): boolean {
    return this.runningShellIds.some(
      (shellId) => !this.shellFolds.some((fold) => fold.shellId === shellId),
    );
  }

  async setViewMode(viewMode: ViewMode): Promise<void> {
    const application = this.application;
    if (application === null || application.preferences.viewMode === viewMode)
      return;
    this.application = {
      ...application,
      preferences: { ...application.preferences, viewMode },
    };
    await Promise.resolve();
    if (
      viewMode !== 'verbose' &&
      this.visibleFeedCount < FEED_FILL_MINIMUM &&
      this.oldestCursor !== null
    )
      void this.loadOlder(FEED_FILL_MINIMUM);
    try {
      await saveViewMode(this.sessionId, viewMode);
    } catch (error) {
      this.application = application;
      this.applicationFailure = message(error);
    }
  }

  pause(): void {
    if (this.stream === null) return;
    this.stream.close();
    this.stream = null;
    this.streamState = 'paused';
  }

  resume(): void {
    if (this.stream === null && this.streamState !== 'paused') return;
    this.resumedAt = performance.now();
    this.streamRecovery.resume();
    if (!socketAvailable())
      void this.loadApplication(this.backgroundReads.signal);
  }

  async retryCatalog(): Promise<void> {
    if (this.catalogState === 'loading') return;
    await this.loadCatalogAndCapabilities(new AbortController().signal);
  }

  async setNotificationsMuted(muted: boolean): Promise<void> {
    const application = this.application;
    if (
      application === null ||
      application.preferences.notificationsMuted === muted
    )
      return;
    this.application = {
      ...application,
      preferences: { ...application.preferences, notificationsMuted: muted },
    };
    try {
      await saveNotificationsMuted(this.sessionId, muted);
    } catch (error) {
      this.application = application;
      this.applicationFailure = message(error);
    }
  }

  async setTasksHidden(hidden: boolean): Promise<void> {
    const application = this.application;
    if (application === null || application.preferences.tasksHidden === hidden)
      return;
    this.application = {
      ...application,
      preferences: { ...application.preferences, tasksHidden: hidden },
    };
    try {
      await saveTasksHidden(this.sessionId, hidden);
    } catch (error) {
      this.application = application;
      this.applicationFailure = message(error);
    }
  }

  restoreComposer(text: string): void {
    this.composerOverride = { sequence: Date.now(), text };
  }

  consumeComposerOverride(sequence: number): void {
    if (this.composerOverride?.sequence === sequence)
      this.composerOverride = null;
  }

  setRewindPicking(picking: boolean): void {
    this.rewindPicking = picking;
  }

  dismissMenus(): void {
    this.dismissMenusSequence += 1;
  }

  async interruptTurn(): Promise<StandardControlOutcome> {
    this.composerFocusSequence += 1;
    const editSequence = this.localDraftSequence;
    const queuedBeforeInterrupt = this.queuedPromptTexts;
    try {
      const result = await interrupt(this.sessionId, newRequestId());
      if (
        result.status === 'acknowledged' &&
        result.kind === 'interrupt' &&
        this.localDraftSequence === editSequence &&
        result.restoredText.trim().length > 0 &&
        !restoredPromptIsQueued(result.restoredText, queuedBeforeInterrupt)
      )
        this.restoreComposer(result.restoredText);
      return result;
    } catch (error) {
      reportClientFailure(this.sessionId, 'interrupt', error);
      throw error;
    }
  }

  beginRewind(): void {
    this.setRewindPicking(true);
  }

  showPendingPrompt(requestId: RequestId, text: string): void {
    if (text.length === 0) return;
    this.pendingPrompts = [
      {
        requestId,
        text,
        confirmed: false,
        tracker: new OptimisticActionTracker(
          this.sessionId,
          'composer',
          text.length,
        ),
      },
      ...this.pendingPrompts,
    ];
  }

  confirmPendingPrompt(requestId: RequestId): void {
    this.pendingPrompts = this.pendingPrompts.map((prompt) =>
      prompt.requestId === requestId ? { ...prompt, confirmed: true } : prompt,
    );
  }

  settlePendingPrompt(
    requestId: RequestId,
    phase: 'reconciled' | 'dropped',
    reason: string | null = null,
  ): void {
    const prompt = this.pendingPrompts.find(
      (candidate) => candidate.requestId === requestId,
    );
    if (prompt === undefined) return;
    prompt.tracker.settle(phase, reason);
    this.pendingPrompts = this.pendingPrompts.filter(
      (candidate) => candidate.requestId !== requestId,
    );
  }

  queuePendingPrompt(requestId: RequestId, text: string): void {
    if (text.length === 0 || this.serverQueuedRequests.has(requestId)) return;
    this.pendingQueuedPrompts = [
      ...this.pendingQueuedPrompts,
      { requestId, text },
    ];
  }

  /**
   * The server removes a delivered prompt from its queue, and a live delivery
   * removes an optimistic prompt. An older prompt of the feed must not hide a
   * queued prompt with the same end.
   */
  get queuedPromptTexts(): readonly string[] {
    const persisted = this.application?.composer.queue?.items ?? [];
    return mergeQueuedPrompts(persisted, this.pendingQueuedPrompts).map(
      (item) => item.text,
    );
  }

  recordBrowserEvent(name: string, details: TelemetryFields = {}): void {
    this.appState.audit.record(this.sessionId, name, details);
  }

  showPendingAction(
    action: Extract<OptimisticAction, 'answer' | 'plan'>,
    attentionId: string,
    characterCount: number | null = null,
  ): void {
    const key = pendingActionKey(action, attentionId);
    this.pendingActions.get(key)?.cancel();
    this.pendingActions.set(
      key,
      new OptimisticActionTracker(this.sessionId, action, characterCount),
    );
  }

  dropPendingAction(
    action: Extract<OptimisticAction, 'answer' | 'plan'>,
    attentionId: string,
    reason: string,
  ): void {
    const key = pendingActionKey(action, attentionId);
    this.pendingActions.get(key)?.settle('dropped', reason);
    this.pendingActions.delete(key);
  }

  private applySnapshot(snapshot: SessionSnapshot): void {
    this.session = snapshot.session;
    this.actors = snapshot.actors;
    this.actorNames.clear();
    for (const actor of this.actors)
      this.actorNames.set(actor.actorId, actor.name);
    this.live = snapshot.live;
    this.selectHarness(snapshot.session);
  }

  private selectHarness(session: Session): void {
    this.harness =
      this.appState.harnesses.find((row) => row.name === session.harness) ??
      null;
    this.capabilities = this.harness?.capabilities ?? NO_CAPABILITIES;
  }

  private async loadApplication(signal: AbortSignal): Promise<void> {
    const request = ++this.applicationRequest;
    this.applicationState = 'loading';
    try {
      const application = await readSessionApplication(this.sessionId, signal);
      if (cancelled(signal) || request !== this.applicationRequest) return;
      this.application = application;
      this.adoptServerQueue(application);
      this.applicationState = 'ready';
    } catch (error) {
      if (cancelled(signal) || request !== this.applicationRequest) return;
      this.applicationState = 'failed';
      this.applicationFailure = message(error);
    }
  }

  private async loadCatalogAndCapabilities(signal: AbortSignal): Promise<void> {
    this.catalogState = 'loading';
    await this.appState.loadHarnesses(signal);
    if (cancelled(signal)) return;
    const session = this.session;
    if (session === null) {
      this.catalogState = 'failed';
      this.catalogFailure = 'session facts are unavailable';
      this.capabilities = NO_CAPABILITIES;
      return;
    }
    this.selectHarness(session);
    try {
      const catalog = await readHarnessCatalog(
        session.harness,
        this.sessionId,
        session.workingDirectory,
        signal,
      );
      if (cancelled(signal)) return;
      this.catalog = catalog;
      this.catalogState = 'ready';
    } catch (error) {
      if (cancelled(signal)) return;
      this.catalogState = 'failed';
      this.catalogFailure = message(error);
    }
  }

  // An older page can move the reader away from the latest activity.
  // Pending controls need every missed event to confirm their results.
  private canRefreshFeed(): boolean {
    const route = this.appState.route;
    return (
      route.kind === 'session' &&
      route.tab === 'mirror' &&
      route.extensionView === undefined &&
      window.scrollY <= 0 &&
      !this.loadingOlder &&
      !this.rewindPicking &&
      !this.hasUnsentInput &&
      this.launchPrompt === '' &&
      this.pendingPrompts.length === 0 &&
      this.pendingQueuedPrompts.length === 0 &&
      this.pendingActions.size === 0
    );
  }

  private connect(
    cursor: number,
    signal: AbortSignal,
    resetOnBacklog = false,
  ): void {
    if (!socketAvailable() && typeof EventSource === 'undefined') return;
    this.stream?.close();
    if (document.visibilityState === 'hidden') {
      this.stream = null;
      this.streamState = 'paused';
      return;
    }
    let firstApplication = true;
    this.streamState = 'loading';
    this.stream = new SessionStream(
      this.sessionId,
      {
        cursor,
        viewRevision: this.viewRevision,
        entryCursor: this.entryCursor,
        resetOnBacklog,
      },
      {
        opened: () => {
          this.streamRecovery.opened();
          this.streamState = 'ready';
          this.streamFailure = null;
          this.appState.audit.markStream(
            `session:${this.sessionId}:${this.actorId ?? ''}`,
            true,
            this.sessionId,
            { actor_id: this.actorId ?? null },
          );
        },
        disconnected: () => {
          this.streamState = 'failed';
          this.appState.audit.markStream(
            `session:${this.sessionId}:${this.actorId ?? ''}`,
            false,
            this.sessionId,
            { actor_id: this.actorId ?? null },
          );
          this.streamRecovery.disconnected();
        },
        delta: (frame, nextCursor) => {
          this.applyDelta(frame, nextCursor);
        },
        application: (application) => {
          // A late HTTP response must not replace a newer queue or draft.
          this.applicationRequest += 1;
          const current = this.application;
          // The view saves the other preferences itself, and a frame can
          // come before the server has that save.
          this.application =
            current === null || (firstApplication && socketAvailable())
              ? application
              : {
                  ...application,
                  preferences: {
                    ...current.preferences,
                    goalHidden: application.preferences.goalHidden,
                  },
                };
          firstApplication = false;
          this.adoptServerQueue(application);
          this.applicationState = 'ready';
        },
        reset: (viewRevision, reason) => {
          // The user can scroll or send a prompt while the server reads.
          // In that case, ask for all changes from the original position.
          if (reason === 'backlog' && !this.canRefreshFeed()) {
            this.connect(cursor, signal);
            return;
          }
          // A history switch or a large backlog needs a fresh first page.
          // Reconnect after that page with normal delivery to avoid a loop.
          this.stream = null;
          this.backgroundReads.abort();
          this.backgroundReads = new AbortController();
          this.viewRevision = viewRevision;
          this.loadingOlder = false;
          this.olderFailure = null;
          this.entries = [];
          this.pushedShellRows = [];
          this.oldestCursor = null;
          this.entryCursor = null;
          this.firstPageAt = null;
          void this.initialize(signal);
        },
        invalid: (error) => {
          this.streamState = 'failed';
          this.streamFailure = error.message;
          this.recordBrowserEvent('sse.invalid', {
            stream: 'session',
            actor_id: this.actorId ?? null,
            error: error.message,
          });
        },
      },
    );
  }

  private adoptServerQueue(application: SessionApplication): void {
    const items = application.composer.queue?.items ?? [];
    for (const item of items) this.serverQueuedRequests.add(item.requestId);
    this.pendingQueuedPrompts = this.pendingQueuedPrompts.filter(
      (prompt) => !this.serverQueuedRequests.has(prompt.requestId),
    );
  }

  private markFirstPaint(cursor: number, entries: readonly Entry[]): void {
    if (this.resumedAt !== null && entries.length > 0) {
      const start = this.resumedAt;
      this.resumedAt = null;
      // Allow a paint between the two frames. This is an estimate.
      requestAnimationFrame(() =>
        requestAnimationFrame(() => {
          if (
            this.streamSignal === null ||
            this.resumedAt !== null ||
            document.hidden
          )
            return;
          this.recordBrowserEvent('session.first_paint', {
            elapsed_ms: Math.round(performance.now() - start),
            cursor,
          });
        }),
      );
    }
  }

  private applyDelta(frame: SessionStreamDelta, cursor: number): void {
    if (frame.session !== null) {
      // A session that stops is not live. A session that starts again is
      // live: a resume keeps the session id and opens a new window.
      if (frame.session.state !== 'running') this.live = false;
      else if (this.session?.state !== 'running') this.live = true;
      this.session = frame.session;
    }
    this.actors = mergeActors(this.actors, frame.actors);
    for (const actor of frame.actors)
      this.actorNames.set(actor.actorId, actor.name);
    this.cursor = cursor;
    this.entryCursor = highestRow(this.entryCursor, frame.entries);
    const actorId = this.scopedActorId;
    const entries =
      actorId === null
        ? frame.entries
        : entriesForActor(frame.entries, actorId);
    this.reconcilePrompts(entries);
    this.reconcilePendingActions(entries);
    const current = this.entries;
    this.entries = prependLiveEntries(current, entries);
    this.markFirstPaint(cursor, entries);
    const pushedOut = pushedOutEntries(current, this.entries);
    if (pushedOut.length === 0) return;
    // Live rows pushed the oldest rows out, so the next older page reads them again.
    this.oldestCursor = Math.min(...this.entries.map((entry) => entry.cursor));
    this.pushedShellRows = [
      ...runningShellRows(pushedOut, this.runningShellIds),
      ...this.pushedShellRows,
    ];
  }

  /**
   * The harness takes prompts in the order that they come. So a delivered
   * prompt settles the oldest pending prompt with the same end, and also each
   * older pending prompt: the harness lost it, or a person changed its text
   * in the terminal.
   */
  private reconcilePrompts(entries: readonly Entry[]): void {
    for (const entry of entries) {
      const delivered = deliveredPrompt(entry);
      if (delivered === null) continue;
      this.launchPrompt = '';
      const index = oldestPromptMatch(this.pendingPrompts, delivered);
      const pending = this.pendingPrompts[index];
      if (pending !== undefined) {
        const older = this.pendingPrompts.slice(index + 1);
        this.settlePendingPrompt(pending.requestId, 'reconciled');
        for (const prompt of older)
          this.settlePendingPrompt(prompt.requestId, 'dropped', 'superseded');
      }
      const queued = this.pendingQueuedPrompts.find((prompt) =>
        promptMatches(delivered, prompt.text),
      );
      if (queued !== undefined)
        this.pendingQueuedPrompts = this.pendingQueuedPrompts.filter(
          (prompt) => prompt.requestId !== queued.requestId,
        );
    }
  }

  private reconcilePendingActions(entries: readonly Entry[]): void {
    for (const entry of entries) {
      let action: 'answer' | 'plan' | null = null;
      let attentionId: string | null = null;
      if (entry.type === 'question_answered') {
        action = 'answer';
        attentionId = entry.body.attentionId;
      } else if (entry.type === 'plan_resolved') {
        action = 'plan';
        attentionId = entry.body.attentionId;
      }
      if (action === null || attentionId === null) continue;
      const key = pendingActionKey(action, attentionId);
      this.pendingActions.get(key)?.settle('reconciled');
      this.pendingActions.delete(key);
    }
  }
}

function pendingActionKey(
  action: Extract<OptimisticAction, 'answer' | 'plan'>,
  attentionId: string,
): string {
  return `${action}:${attentionId}`;
}
