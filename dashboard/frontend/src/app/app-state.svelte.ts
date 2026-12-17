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
import { Launch } from '../new-session/launch.svelte';
import type { SessionId } from './domain-ids';
import { closeSession } from '../api/controls';
import { readSession, readSessionList } from '../api/session-data';
import type { GlobalStreamDelta } from '../api/stream-decoder';
import type { TelemetryFields } from '../api/browser-telemetry';
import type { GlobalApplication } from '../application/model';
import type { HarnessDescription } from '../harnesses/model';
import type {
  LaunchDisplay,
  LaunchInput,
  NewSessionSeed,
} from '../new-session/model';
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
import { DashboardTheme } from './theme.svelte';

export type ConnectionState = 'connecting' | 'connected' | 'disconnected';
export type LoadState = 'idle' | 'loading' | 'ready' | 'failed';

const NO_HIDDEN_DIRECTORIES: ReadonlyMap<string, number> = new Map();
const TOAST_LIFETIME_MS = 7_000;

export type ToastNotice = {
  readonly id: number;
  readonly kind: 'ask' | 'done' | '';
  readonly heading: string;
  readonly detail: string;
  readonly action: (() => void) | null;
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
  private readonly adoptions = new SvelteMap<SessionId, AbortController>();
  private readonly closeTrackers = new SvelteMap<
    SessionSnapshot['session']['sessionId'],
    OptimisticActionTracker
  >();
  private harnessRequest: Promise<void> | null = null;
  private applicationStreamSequence = 0;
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
  readonly theme = new DashboardTheme();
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
  readonly launches = new SvelteMap<string, Launch>();
  readonly pendingLaunch = $derived(
    this.route.kind === 'launching'
      ? (this.launches.get(this.route.launchId) ?? null)
      : null,
  );
  readonly launchDrafts = new SvelteMap<
    SessionId,
    { draft: string; prompt: string }
  >();
  toasts = $state<readonly ToastNotice[]>([]);
  newSessionRequest = $state<{
    readonly sequence: number;
    readonly workingDirectory: string;
  } | null>(null);

  readonly inSession = $derived(
    isSessionRoute(this.route) || this.pendingLaunch !== null,
  );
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
    this.route = parseHash(hash);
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
      for (const row of list.sessions) this.stopAdoption(row.session.sessionId);
      this.resolveLaunches();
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
    for (const session of frame.sessions) {
      if (session.state !== 'running') {
        this.stopAdoption(session.sessionId);
        this.launchDrafts.delete(session.sessionId);
      }
    }
    for (const id of result.adopt) this.adoptSession(id);
    this.resolveLaunches();
  }

  private applyApplication(application: GlobalApplication): void {
    const hadApplication = this.application !== null;
    const previousNotice = this.application?.notifications.latest ?? null;
    this.application = application;
    this.push.present(this.sessions);
    this.theme.accept(application.preferences.theme);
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

  // A running event can arrive before the pane thread tags the terminal.
  // Read only that session again. A headless session must not cause endless reads.
  private adoptSession(id: SessionId): void {
    if (this.adoptions.has(id)) return;
    const controller = new AbortController();
    this.adoptions.set(id, controller);
    const started = Date.now();
    const recovery = new StreamRecovery(() => {
      void read();
    });
    controller.signal.addEventListener(
      'abort',
      () => {
        recovery.destroy();
      },
      {
        once: true,
      },
    );
    const read = async (): Promise<void> => {
      try {
        const snapshot = await readSession(id, controller.signal);
        if (controller.signal.aborted) return;
        if (snapshot.live) {
          this.stopAdoption(id);
          if (
            !this.allSessions.some((known) => known.session.sessionId === id)
          ) {
            this.allSessions = [...this.allSessions, snapshot];
            void this.badges.refresh(snapshot.session);
          }
          this.resolveLaunches();
          return;
        }
        if (snapshot.session.state === 'finished' && !this.resuming(id)) {
          this.stopAdoption(id);
          return;
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        this.audit.record(id, 'session.adopt.fail', { error: message(error) });
      }
      if (Date.now() - started < (this.resuming(id) ? 120_000 : 15_000))
        recovery.disconnected();
      else this.stopAdoption(id);
    };
    void read();
  }

  private resuming(id: SessionId): boolean {
    return [...this.launches.values()].some(
      (launch) =>
        launch.input.resumeSessionId === id && launch.failure === null,
    );
  }

  private stopAdoption(id: SessionId): void {
    this.adoptions.get(id)?.abort();
    this.adoptions.delete(id);
  }

  navigate(
    route: Exclude<Route, { readonly kind: 'not-found' }>,
    replace = false,
  ): void {
    const hash = formatRoute(route);
    if (replace) {
      window.location.replace(hash);
      this.readHash(hash);
      return;
    }
    window.location.hash = hash;
    this.readHash(hash);
  }

  async beginLaunch(
    input: LaunchInput,
    display: LaunchDisplay,
    retry: NewSessionSeed,
  ): Promise<void> {
    const launch = new Launch(input, display, this.audit, retry);
    this.launches.set(launch.id, launch);
    this.navigate({ kind: 'launching', launchId: launch.id });
    await this.startLaunch(launch);
  }

  async beginComposerResume(
    input: LaunchInput,
    display: LaunchDisplay,
    timedOut: () => void,
  ): Promise<void> {
    const launch = new Launch(input, display, this.audit, null);
    this.launches.set(launch.id, launch);
    await this.startLaunch(launch, timedOut);
  }

  private async startLaunch(
    launch: Launch,
    timedOut?: () => void,
  ): Promise<void> {
    try {
      await launch.start(() => {
        if (timedOut !== undefined) {
          this.launches.delete(launch.id);
          timedOut();
        } else {
          launch.failure =
            'The session did not appear. Check the terminal before you try again.';
        }
      });
    } catch (error) {
      launch.stop();
      if (!this.launches.has(launch.id)) return;
      if (timedOut !== undefined) {
        this.launches.delete(launch.id);
        throw error;
      }
      launch.failure = message(error);
      return;
    }
    // A session event can arrive before the HTTP response.
    this.resolveLaunches();
    if (
      launch.input.resumeSessionId !== null &&
      this.launches.has(launch.id) &&
      launch.failure === null
    )
      this.adoptSession(launch.input.resumeSessionId);
  }

  requestNewSession(workingDirectory = ''): void {
    this.newSessionRequest = { sequence: Date.now(), workingDirectory };
  }

  private resolveLaunches(): void {
    for (const launch of this.launches.values()) {
      const match = this.sessions.find((session) => launch.matches(session));
      if (match === undefined) continue;
      const id = match.session.sessionId;
      const open = this.pendingLaunch === launch;
      launch.record(
        'matched',
        { quiet: !open, window_id: launch.windowId },
        id,
      );
      launch.stop();
      this.launches.delete(launch.id);
      if (launch.draft || (open && launch.input.resumeSessionId === null))
        this.launchDrafts.set(id, {
          draft: launch.draft,
          prompt:
            open && launch.input.resumeSessionId === null
              ? launch.display.prompt
              : '',
        });
      if (open)
        this.navigate({ kind: 'session', sessionId: id, tab: 'mirror' }, true);
    }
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
    for (const launch of this.launches.values()) launch.stop();
    this.launches.clear();
    this.launchDrafts.clear();
    for (const id of this.adoptions.keys()) this.stopAdoption(id);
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
