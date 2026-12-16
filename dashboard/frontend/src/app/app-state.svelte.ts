import { socketAvailable } from '../api/live-source';
import { RepositoryBadges } from '../sessions/repository-badges.svelte';
import { SvelteMap, SvelteSet } from 'svelte/reactivity';

import {
  hideDirectory,
  readGlobalApplication,
  setHarnessVisibility,
  setGlobalNotifications,
} from '../api/application';
import { GlobalStream } from '../api/global-stream';
import { readHarnesses } from '../api/harnesses';
import { HttpFailure } from '../api/client';
import { launchSession } from '../api/new-session';
import { closeSession } from '../api/controls';
import { readSession, readSessionList } from '../api/session-data';
import type { GlobalStreamDelta } from '../api/stream-decoder';
import type { TelemetryFields } from '../api/browser-telemetry';
import type { GlobalApplication } from '../application/model';
import type { HarnessDescription } from '../harnesses/model';
import type { LaunchDisplay, LaunchInput } from '../new-session/model';
import { reduceGlobalDelta } from '../sessions/global-reducer';
import type { SessionSnapshot } from '../sessions/model';
import type { SessionViewState } from '../sessions/session-view-state.svelte';
import { BrowserAudit } from '../shared/browser/browser-audit';
import {
  newClientId,
  newRequestId,
  stableDeviceId,
} from '../shared/browser/identity';
import {
  OptimisticActionTracker,
  reportClientFailure,
} from '../shared/browser/optimistic-action';
import { PresenceController } from '../shared/browser/presence';
import {
  browserNotificationPermission,
  PushNotificationController,
} from '../shared/browser/push-notifications';
import { StreamRecovery } from '../shared/browser/stream-recovery';
import { formatRoute, isSessionRoute, parseHash } from './route';
import type { Route } from './route';

export type ConnectionState = 'connecting' | 'connected' | 'disconnected';
export type LoadState = 'idle' | 'loading' | 'ready' | 'failed';

const NO_HIDDEN_DIRECTORIES: ReadonlyMap<string, number> = new Map();
const LAUNCH_TIMEOUT_MS = 120_000;
const TOAST_LIFETIME_MS = 7_000;

export type ToastNotice = {
  readonly id: number;
  readonly kind: 'ask' | 'done' | '';
  readonly heading: string;
  readonly detail: string;
  readonly action: (() => void) | null;
};

export type PendingLaunch = {
  readonly generation: number;
  readonly input: LaunchInput;
  readonly display: LaunchDisplay;
  readonly startedAt: number;
  readonly knownSessionIds: ReadonlySet<string>;
  readonly liveSessionIds: ReadonlySet<string>;
  readonly quiet: boolean;
  readonly windowId: string | null;
};

export class AppState {
  private globalStream: GlobalStream | null = null;
  // The history view that the loaded list belongs to; null until a reset names one.
  private viewRevision: number | null = null;
  private readonly streamRecovery = new StreamRecovery(() => {
    const signal = this.lifecycleSignal;
    if (signal === null || signal.aborted) return;
    this.openGlobalStream(
      this.listState === 'ready' ? this.sessionCursor : 0,
      signal,
    );
  });
  private lifecycleSignal: AbortSignal | null = null;
  private bootId: string | null = null;
  private readonly adoptingSessions = new SvelteSet<string>();
  private readonly closeTrackers = new SvelteMap<
    SessionSnapshot['session']['sessionId'],
    OptimisticActionTracker
  >();
  private harnessRequest: Promise<void> | null = null;
  private applicationStreamSequence = 0;
  private resumeTimer: ReturnType<typeof setTimeout> | null = null;
  private launchTimer: ReturnType<typeof setTimeout> | null = null;
  private launchGeneration = 0;
  private toastSequence = 0;
  private readonly toastTimers = new SvelteMap<
    number,
    ReturnType<typeof setTimeout>
  >();
  readonly badges = new RepositoryBadges();
  readonly clientId = newClientId();
  readonly deviceId = stableDeviceId(localStorage, this.clientId);
  readonly audit = new BrowserAudit(this.clientId, this.deviceId, () =>
    this.connectionFacts(),
  );
  private readonly presence = new PresenceController(this.deviceId, () =>
    isSessionRoute(this.route) ? this.route.sessionId : null,
  );
  private readonly push = new PushNotificationController(
    this.deviceId,
    (error) => {
      this.audit.record(null, 'push.fail', { error: message(error) });
    },
  );

  route = $state<Route>({ kind: 'list' });
  connection = $state<ConnectionState>('connecting');
  notificationsEnabled = $state(true);
  updateAvailable = $state(false);
  notificationsBusy = $state(false);
  browserNotificationPermission = $state<
    NotificationPermission | 'unavailable'
  >(browserNotificationPermission());
  activeSession = $state<SessionViewState | null>(null);
  private allSessions = $state.raw<readonly SessionSnapshot[]>([]);
  readonly sessions = $derived(
    this.allSessions.filter(({ session }) =>
      this.harnessEnabled(session.harness),
    ),
  );
  readonly closingSessions = new SvelteSet<
    SessionSnapshot['session']['sessionId']
  >();
  sessionCursor = $state(0);
  listState = $state<LoadState>('idle');
  applicationState = $state<LoadState>('idle');
  application = $state.raw<GlobalApplication | null>(null);
  allHarnesses = $state.raw<readonly HarnessDescription[]>([]);
  private readonly hiddenHarnesses = $derived(
    this.application?.preferences.hiddenHarnesses ?? [],
  );
  readonly savingHarnesses = new SvelteMap<string, boolean>();
  readonly harnesses = $derived(
    this.allHarnesses.filter(({ name }) => this.harnessEnabled(name)),
  );
  readonly canLaunch = $derived(this.harnesses.some((item) => item.launchable));
  harnessState = $state<LoadState>('idle');
  pendingLaunch = $state<PendingLaunch | null>(null);
  launchFailure = $state<string | null>(null);
  toasts = $state<readonly ToastNotice[]>([]);
  newSessionRequest = $state<{
    readonly sequence: number;
    readonly workingDirectory: string;
  } | null>(null);

  readonly inSession = $derived(isSessionRoute(this.route));
  readonly hiddenDirectories = $derived(
    this.application?.preferences.hiddenDirectories ?? NO_HIDDEN_DIRECTORIES,
  );

  constructor(initialHash: string) {
    this.route = parseHash(initialHash);
  }

  harnessEnabled(name: string): boolean {
    return (
      this.savingHarnesses.get(name) ?? !this.hiddenHarnesses.includes(name)
    );
  }

  async setHarnessEnabled(name: string, enabled: boolean): Promise<void> {
    this.savingHarnesses.set(name, enabled);
    try {
      await setHarnessVisibility(name, enabled);
    } catch (error) {
      this.showToast('ask', 'Could not save harness settings', message(error));
    } finally {
      this.savingHarnesses.delete(name);
    }
  }

  readHash(hash: string): void {
    const route = parseHash(hash);
    if (this.pendingLaunch !== null && route.kind !== 'launching')
      this.pendingLaunch = { ...this.pendingLaunch, quiet: true };
    this.route = route;
    this.presence.beat();
  }

  async initialize(signal: AbortSignal): Promise<void> {
    this.lifecycleSignal = signal;
    signal.addEventListener(
      'abort',
      () => {
        this.globalStream?.close();
        this.globalStream = null;
      },
      { once: true },
    );
    this.presence.start();
    void this.push.start().then(() => {
      this.browserNotificationPermission = browserNotificationPermission();
      this.push.present(this.sessions);
    });
    document.addEventListener('visibilitychange', this.refreshWhenVisible);
    const navigation =
      typeof PerformanceNavigationTiming === 'undefined'
        ? undefined
        : performance.getEntriesByType('navigation')[0];
    this.audit.record(null, 'boot', {
      navigation:
        navigation && 'type' in navigation ? String(navigation.type) : null,
      script:
        document
          .querySelector('script[type="module"][src]')
          ?.getAttribute('src') ?? null,
      style:
        document
          .querySelector('link[rel="stylesheet"]')
          ?.getAttribute('href') ?? null,
      online: navigator.onLine,
      visibility: document.visibilityState,
    });
    this.applicationState = 'loading';
    const applicationRequest = socketAvailable()
      ? undefined
      : this.loadApplication(signal);
    const harnessRequest = this.loadHarnesses(signal);
    await this.loadSessions(signal);
    if (!signal.aborted) {
      this.openGlobalStream(
        this.listState === 'ready' ? this.sessionCursor : 0,
        signal,
      );
    }
    await Promise.all([applicationRequest, harnessRequest]);
  }

  async loadSessions(signal?: AbortSignal): Promise<void> {
    if (this.listState !== 'ready') this.listState = 'loading';
    try {
      const list = await readSessionList(signal);
      this.allSessions = list.sessions;
      for (const row of list.sessions) void this.badges.refresh(row.session);
      this.sessionCursor = list.cursor;
      this.listState = 'ready';
      this.push.present(this.sessions);
    } catch {
      this.listState = 'failed';
    }
  }

  async loadApplication(signal?: AbortSignal): Promise<void> {
    const streamSequence = this.applicationStreamSequence;
    this.applicationState = 'loading';
    try {
      const application = await readGlobalApplication(signal);
      if (streamSequence !== this.applicationStreamSequence) return;
      this.applyApplication(application);
      this.applicationState = 'ready';
    } catch {
      if (streamSequence !== this.applicationStreamSequence) return;
      this.applicationState = 'failed';
    }
  }

  async setNotificationsEnabled(enabled: boolean): Promise<void> {
    if (this.notificationsBusy || enabled === this.notificationsEnabled) return;
    this.notificationsBusy = true;
    try {
      await setGlobalNotifications(enabled);
      this.notificationsEnabled = enabled;
      if (this.application !== null)
        this.application = {
          ...this.application,
          notifications: { ...this.application.notifications, enabled },
        };
      this.showToast(
        'done',
        enabled ? 'alerts on' : 'alerts off',
        enabled ? 'every session can notify' : 'all sessions silenced',
      );
    } catch (error) {
      this.showToast('ask', 'alerts toggle failed', message(error));
    } finally {
      this.notificationsBusy = false;
    }
  }

  async requestBrowserNotifications(): Promise<void> {
    try {
      this.browserNotificationPermission = await this.push.requestPermission();
    } catch (error) {
      this.browserNotificationPermission = browserNotificationPermission();
      this.audit.record(null, 'push.fail', { error: message(error) });
    }
  }

  async hideWorkingDirectory(workingDirectory: string): Promise<void> {
    const application = this.application;
    if (application === null) return;
    const optimistic = new SvelteMap(application.preferences.hiddenDirectories);
    optimistic.set(workingDirectory, Date.now() / 1_000);
    this.replaceHiddenDirectories(optimistic);
    try {
      this.replaceHiddenDirectories(await hideDirectory(workingDirectory));
    } catch (error) {
      const restored = new SvelteMap(
        this.application?.preferences.hiddenDirectories ?? optimistic,
      );
      restored.delete(workingDirectory);
      this.replaceHiddenDirectories(restored);
      this.showToast('ask', 'hide failed', message(error));
    }
  }

  showToast(
    kind: ToastNotice['kind'],
    heading: string,
    detail = '',
    action: (() => void) | null = null,
  ): void {
    const id = (this.toastSequence += 1);
    this.toasts = [...this.toasts, { id, kind, heading, detail, action }];
    this.toastTimers.set(
      id,
      setTimeout(() => {
        this.dismissToast(id);
      }, TOAST_LIFETIME_MS),
    );
  }

  dismissToast(id: number, action: (() => void) | null = null): void {
    const timer = this.toastTimers.get(id);
    if (timer !== undefined) clearTimeout(timer);
    this.toastTimers.delete(id);
    this.toasts = this.toasts.filter((toast) => toast.id !== id);
    action?.();
  }

  async loadHarnesses(signal?: AbortSignal): Promise<void> {
    if (this.harnessState === 'ready') {
      return;
    }
    if (this.harnessRequest !== null) {
      return this.harnessRequest;
    }
    this.harnessState = 'loading';
    const request = this.fetchHarnesses(signal);
    this.harnessRequest = request;
    try {
      await request;
    } finally {
      if (this.harnessRequest === request) {
        this.harnessRequest = null;
      }
    }
  }

  private async fetchHarnesses(signal?: AbortSignal): Promise<void> {
    try {
      this.allHarnesses = await readHarnesses(signal);
      this.harnessState = 'ready';
    } catch {
      this.harnessState = 'failed';
    }
  }

  private openGlobalStream(cursor: number, signal: AbortSignal): void {
    if (!socketAvailable() && typeof EventSource === 'undefined') {
      return;
    }
    this.globalStream?.close();
    this.connection = 'connecting';
    this.globalStream = new GlobalStream(
      { cursor, viewRevision: this.viewRevision },
      {
        opened: () => {
          this.streamRecovery.opened();
          this.connection = 'connected';
          this.audit.markStream('global', true);
        },
        disconnected: () => {
          this.connection = 'disconnected';
          this.audit.markStream('global', false);
          this.streamRecovery.disconnected();
        },
        delta: (frame, cursor) => {
          this.applyGlobalDelta(frame);
          if (cursor !== null) this.sessionCursor = cursor;
        },
        application: (application) => {
          this.applicationStreamSequence += 1;
          this.applyApplication(application);
          this.applicationState = 'ready';
        },
        ready: (bootId) => {
          if (this.bootId === null) {
            this.bootId = bootId;
            this.audit.record(null, 'hello', { boot: bootId });
          } else if (this.bootId !== bootId) {
            this.audit.record(null, 'stale', {
              previous_boot: this.bootId,
              next_boot: bootId,
            });
            void this.audit.flush();
            void this.checkForUpdate(signal);
            this.bootId = bootId;
            this.globalStream?.close();
            this.globalStream = null;
            this.connection = 'connecting';
            void this.reloadAndReconnect(signal);
          }
        },
        reset: (viewRevision) => {
          // A history switch rewrote rows that the list has.
          this.viewRevision = viewRevision;
          this.globalStream = null;
          this.connection = 'connecting';
          void this.reloadAndReconnect(signal);
        },
        invalid: (error) => {
          this.connection = 'disconnected';
          this.audit.record(null, 'sse.invalid', {
            stream: 'global',
            error: error.message,
          });
        },
      },
    );
  }

  private async checkForUpdate(signal: AbortSignal): Promise<void> {
    try {
      const response = await fetch('/', { cache: 'no-store', signal });
      if (!response.ok) return;
      const next = new DOMParser().parseFromString(
        await response.text(),
        'text/html',
      );
      const assets = (page: Document) =>
        Array.from(
          page.querySelectorAll(
            'script[type="module"][src], link[rel="stylesheet"]',
          ),
          (element) =>
            element.getAttribute('src') ?? element.getAttribute('href'),
        ).join(' ');
      const build = assets(next);
      if (build && !signal.aborted)
        this.updateAvailable = build !== assets(document);
    } catch {
      // A server restart can interrupt this optional check.
    }
  }

  /** Read a new list and application, then reopen the stream from them. */
  private async reloadAndReconnect(signal: AbortSignal): Promise<void> {
    await Promise.all([
      this.loadSessions(signal),
      socketAvailable() ? undefined : this.loadApplication(signal),
    ]);
    if (signal.aborted) return;
    this.openGlobalStream(
      this.listState === 'ready' ? this.sessionCursor : 0,
      signal,
    );
  }

  private applyGlobalDelta(frame: GlobalStreamDelta): void {
    const result = reduceGlobalDelta(this.allSessions, frame);
    this.allSessions = result.sessions;
    this.push.present(this.sessions);
    this.reconcileSessionCloses();
    for (const id of result.adopt) {
      void this.adoptSession(id);
    }
    this.resolvePendingLaunch();
  }

  private applyApplication(application: GlobalApplication): void {
    const hadApplication = this.application !== null;
    const previousNotice = this.application?.notifications.latest ?? null;
    this.application = application;
    this.push.present(this.sessions);
    this.notificationsEnabled = application.notifications.enabled;
    this.presence.setLifetime(application.preferences.limits.presenceSeconds);
    const notice = application.notifications.latest;
    if (
      hadApplication &&
      notice !== null &&
      previousNotice?.revision !== notice.revision
    )
      this.announceNotice(notice);
  }

  async requestSessionClose(
    sessionId: SessionSnapshot['session']['sessionId'],
  ): Promise<boolean> {
    if (this.closingSessions.has(sessionId)) return false;
    this.closingSessions.add(sessionId);
    const tracker = new OptimisticActionTracker(sessionId, 'close');
    this.closeTrackers.set(sessionId, tracker);
    try {
      const result = await closeSession(sessionId, newRequestId());
      if (result.status !== 'acknowledged') {
        this.dropSessionClose(sessionId, result.reason ?? result.status);
        this.showToast(
          'ask',
          'close failed',
          result.reason ?? 'the session did not confirm the action',
        );
        return false;
      }
      // Acknowledgement means the terminal close itself succeeded.  Remove
      // the card immediately instead of leaving a stale live session visible
      // until the global SSE frame catches up.  The eventual durable frame is
      // idempotent against the already-absent card.
      this.allSessions = this.allSessions.filter(
        (snapshot) => snapshot.session.sessionId !== sessionId,
      );
      this.reconcileSessionCloses();
      this.push.present(this.sessions);
      this.showToast('done', 'session closed', 'terminal tab closed');
      return true;
    } catch (error) {
      this.dropSessionClose(sessionId, 'failed');
      reportClientFailure(sessionId, 'close', error);
      this.showToast('ask', 'close failed', message(error));
      return false;
    }
  }

  private async adoptSession(
    id: SessionSnapshot['session']['sessionId'],
  ): Promise<void> {
    if (this.adoptingSessions.has(id)) {
      return;
    }
    this.adoptingSessions.add(id);
    try {
      const snapshot = await readSession(id);
      if (this.pendingLaunch?.input.resumeSessionId === id) {
        this.audit.record(id, 'resume.snapshot', {
          state: snapshot.session.state,
          live: snapshot.live,
          cursor: snapshot.cursor,
        });
      }
      if (!snapshot.live) return;
      if (
        !this.allSessions.some(
          (known) => known.session.sessionId === snapshot.session.sessionId,
        )
      ) {
        this.allSessions = [...this.allSessions, snapshot];
        void this.badges.refresh(snapshot.session);
      }
      this.resolvePendingLaunch();
    } catch (error) {
      // A later stream frame can retry adoption. The audit channel owns detail.
      this.audit.record(id, 'session.adopt.fail', {
        error: error instanceof Error ? error.message : String(error),
      });
    } finally {
      this.adoptingSessions.delete(id);
    }
  }

  navigate(
    route: Exclude<Route, { readonly kind: 'not-found' }>,
    replace = false,
  ): void {
    const hash = formatRoute(route);
    if (replace) {
      window.location.replace(hash);
      return;
    }
    window.location.hash = hash;
    this.readHash(hash);
  }

  async beginLaunch(input: LaunchInput, display: LaunchDisplay): Promise<void> {
    this.clearLaunchTimer();
    this.launchFailure = null;
    const watch = this.newLaunchWatch(input, display);
    this.pendingLaunch = watch;
    this.navigate({ kind: 'launching' });
    this.launchTimer = setTimeout(() => {
      if (this.pendingLaunch?.generation !== watch.generation) return;
      this.auditResume(watch, 'timeout');
      this.clearLaunchTimer();
      this.pendingLaunch = null;
      this.launchFailure = 'the session never appeared';
    }, LAUNCH_TIMEOUT_MS);
    try {
      const result = await this.requestLaunch(watch);
      if (this.ownsLaunch(watch.generation)) {
        this.pendingLaunch = {
          ...watch,
          windowId: result.windowId,
          input: {
            ...watch.input,
            workingDirectory:
              result.workingDirectory ?? watch.input.workingDirectory,
          },
        };
        this.resolvePendingLaunch();
        if (input.resumeSessionId !== null)
          void this.checkResume(watch.generation, input.resumeSessionId);
      }
    } catch (error) {
      if (this.ownsLaunch(watch.generation)) {
        this.pendingLaunch = null;
        this.clearLaunchTimer();
      }
      this.launchFailure =
        error instanceof Error ? error.message : String(error);
      if (this.route.kind === 'launching') this.navigate({ kind: 'list' });
      throw error;
    }
  }

  async beginComposerResume(
    input: LaunchInput,
    display: LaunchDisplay,
    timedOut: () => void,
  ): Promise<void> {
    this.clearLaunchTimer();
    this.launchFailure = null;
    const watch = this.newLaunchWatch(input, display);
    this.pendingLaunch = watch;
    this.launchTimer = setTimeout(() => {
      if (!this.ownsLaunch(watch.generation)) return;
      this.auditResume(watch, 'timeout');
      this.pendingLaunch = null;
      this.clearLaunchTimer();
      timedOut();
    }, LAUNCH_TIMEOUT_MS);
    try {
      const result = await this.requestLaunch(watch);
      if (this.ownsLaunch(watch.generation)) {
        this.pendingLaunch = { ...watch, windowId: result.windowId };
        this.resolvePendingLaunch();
        if (input.resumeSessionId !== null)
          void this.checkResume(watch.generation, input.resumeSessionId);
      }
    } catch (error) {
      if (this.ownsLaunch(watch.generation)) {
        this.pendingLaunch = null;
        this.clearLaunchTimer();
      }
      throw error;
    }
  }

  cancelLaunchFailure(): void {
    this.launchFailure = null;
  }

  requestNewSession(workingDirectory = ''): void {
    this.newSessionRequest = { sequence: Date.now(), workingDirectory };
  }

  private auditResume(
    watch: PendingLaunch,
    phase: string,
    details: TelemetryFields = {},
  ): void {
    const id = watch.input.resumeSessionId;
    if (id === null) return;
    this.audit.record(id, `resume.${phase}`, {
      generation: watch.generation,
      harness: watch.input.harness,
      elapsed_ms: Date.now() - watch.startedAt,
      ...details,
    });
  }

  private async requestLaunch(watch: PendingLaunch) {
    this.auditResume(watch, 'request', {
      characters: watch.input.initialText?.length ?? 0,
      attachments: watch.input.attachments.length,
    });
    try {
      const result = await launchSession(watch.input);
      if (result.status !== 'started')
        throw new Error(result.reason ?? 'the launch was rejected');
      this.auditResume(watch, 'started', { window_id: result.windowId });
      return result;
    } catch (error) {
      this.auditResume(watch, 'failed', {
        status: error instanceof HttpFailure ? error.status : null,
        error: message(error),
      });
      throw error;
    }
  }

  // The running event can arrive before the terminal has the session tag.
  // Later actor updates do not repeat that event.
  private async checkResume(
    generation: number,
    id: SessionSnapshot['session']['sessionId'],
  ): Promise<void> {
    if (!this.ownsLaunch(generation)) return;
    await this.adoptSession(id);
    if (!this.ownsLaunch(generation)) return;
    this.resumeTimer = setTimeout(() => {
      void this.checkResume(generation, id);
    }, 1000);
  }

  private resolvePendingLaunch(): void {
    const watch = this.pendingLaunch;
    if (watch === null) return;
    const matched = this.sessions.find((snapshot) => {
      const id = snapshot.session.sessionId;
      if (watch.input.resumeSessionId !== null)
        return snapshot.live && id === watch.input.resumeSessionId;
      return (
        snapshot.session.workingDirectory === watch.input.workingDirectory &&
        (!watch.knownSessionIds.has(id) ||
          (snapshot.live && !watch.liveSessionIds.has(id)))
      );
    });
    if (matched === undefined) return;
    this.auditResume(watch, 'matched', { quiet: watch.quiet });
    this.pendingLaunch = null;
    this.clearLaunchTimer();
    if (watch.quiet) return;
    this.navigate(
      {
        kind: 'session',
        sessionId: matched.session.sessionId,
        tab: 'mirror',
      },
      true,
    );
  }

  private newLaunchWatch(
    input: LaunchInput,
    display: LaunchDisplay,
  ): PendingLaunch {
    return {
      generation: (this.launchGeneration += 1),
      input,
      display,
      startedAt: Date.now(),
      knownSessionIds: new SvelteSet(
        this.sessions.map((snapshot) => snapshot.session.sessionId),
      ),
      liveSessionIds: new SvelteSet(
        this.sessions
          .filter((snapshot) => snapshot.live)
          .map((snapshot) => snapshot.session.sessionId),
      ),
      quiet: false,
      windowId: null,
    };
  }

  private clearLaunchTimer(): void {
    if (this.resumeTimer !== null) clearTimeout(this.resumeTimer);
    this.resumeTimer = null;
    if (this.launchTimer === null) return;
    clearTimeout(this.launchTimer);
    this.launchTimer = null;
  }

  private ownsLaunch(generation: number): boolean {
    return this.pendingLaunch?.generation === generation;
  }

  registerSession(view: SessionViewState): () => void {
    this.activeSession = view;
    return () => {
      if (this.activeSession === view) this.activeSession = null;
    };
  }

  destroy(): void {
    this.lifecycleSignal = null;
    this.streamRecovery.destroy();
    this.clearLaunchTimer();
    this.globalStream?.close();
    this.globalStream = null;
    this.badges.destroy();
    this.presence.destroy();
    this.push.destroy();
    document.removeEventListener('visibilitychange', this.refreshWhenVisible);
    for (const timer of this.toastTimers.values()) clearTimeout(timer);
    this.toastTimers.clear();
    for (const tracker of this.closeTrackers.values()) tracker.cancel();
    this.closeTrackers.clear();
    this.closingSessions.clear();
    void this.audit.flush();
    this.audit.destroy();
  }

  private replaceHiddenDirectories(
    hiddenDirectories: ReadonlyMap<string, number>,
  ): void {
    if (this.application === null) return;
    this.application = {
      ...this.application,
      preferences: {
        ...this.application.preferences,
        hiddenDirectories,
      },
    };
  }

  private reconcileSessionCloses(): void {
    for (const sessionId of this.closingSessions) {
      const snapshot = this.sessions.find(
        (candidate) => candidate.session.sessionId === sessionId,
      );
      if (snapshot?.live === true) continue;
      this.closeTrackers.get(sessionId)?.settle('reconciled');
      this.closeTrackers.delete(sessionId);
      this.closingSessions.delete(sessionId);
    }
  }

  private dropSessionClose(
    sessionId: SessionSnapshot['session']['sessionId'],
    reason: string,
  ): void {
    this.closeTrackers.get(sessionId)?.settle('dropped', reason);
    this.closeTrackers.delete(sessionId);
    this.closingSessions.delete(sessionId);
  }

  private announceNotice(
    notice: NonNullable<GlobalApplication['notifications']['latest']>,
  ): void {
    if (
      this.hiddenHarnesses.length > 0 &&
      !this.sessions.some(
        ({ session }) => session.sessionId === notice.sessionId,
      )
    )
      return;
    const visible = document.visibilityState === 'visible';
    const focused = document.hasFocus();
    this.audit.record(notice.sessionId, 'notify.recv', {
      kind: notice.kind,
      shown: visible && focused,
      vis: visible,
      focus: focused,
    });
    if (!visible || !focused) return;
    const asking = notice.kind === 'asking';
    const subject = notice.project || notice.sessionId;
    this.showToast(
      asking ? 'ask' : 'done',
      `${subject}${asking ? ' needs you' : ' is done'}`,
      notice.title ||
        (asking ? 'a question is waiting' : 'finished — your turn'),
      () => {
        this.navigate({
          kind: 'session',
          sessionId: notice.sessionId,
          tab: 'mirror',
        });
      },
    );
  }

  private refreshWhenVisible = (): void => {
    if (document.visibilityState !== 'visible') {
      this.activeSession?.pause();
      return;
    }
    this.audit.record(this.activeSession?.sessionId ?? null, 'page.visible');
    this.activeSession?.resume();
    // Initialization and history resets open their own stream after the list loads.
    if (this.globalStream !== null) this.streamRecovery.resume();
  };

  private connectionFacts(): TelemetryFields {
    return {
      online: navigator.onLine,
      visibility: document.visibilityState,
      view: this.route.kind,
      event_streams: 1 + (this.activeSession === null ? 0 : 1),
      connected: this.connection === 'connected',
    };
  }
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
