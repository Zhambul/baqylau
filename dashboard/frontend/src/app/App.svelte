<script lang="ts">
  import { onMount } from 'svelte';

  import AccountUsageStrip from '../application/components/AccountUsageStrip.svelte';
  import AttentionStrip from '../application/components/AttentionStrip.svelte';
  import StartingSession from '../new-session/StartingSession.svelte';
  import NewSessionModal from '../new-session/NewSessionModal.svelte';
  import type {
    LaunchDisplay,
    LaunchInput,
    NewSessionSeed,
  } from '../new-session/model';
  import SessionListView from '../sessions/components/SessionListView.svelte';
  import SessionView from '../sessions/components/SessionView.svelte';
  import SessionActions from '../sessions/components/SessionActions.svelte';
  import StatsView from '../stats/components/StatsView.svelte';
  import ExtensionsSettings from '../extensions/ExtensionsSettings.svelte';
  import ExtensionSettingsPage from '../extensions/settings/ExtensionSettingsPage.svelte';
  import ExtensionPage from '../extensions/views/ExtensionPage.svelte';
  import RepositoryPage from '../extensions/views/RepositoryPage.svelte';
  import ExtensionSlot from '../extensions/views/ExtensionSlot.svelte';
  import {
    provideWebViewCatalog,
    WebViewCatalog,
  } from '../extensions/views/web-view-catalog.svelte';
  import BrandMark from '../shared/components/BrandMark.svelte';
  import SunMark from '../shared/components/SunMark.svelte';
  import ToastStack from '../shared/components/ToastStack.svelte';
  import { openWithFinicky } from '../shared/browser/finicky';
  import {
    fullscreenActive,
    fullscreenAvailable,
    toggleFullscreen,
  } from '../shared/browser/fullscreen';
  import { WakeLockController } from '../shared/browser/wake-lock';
  import {
    cycleLiveSession,
    handleReadlineKey,
  } from '../shared/browser/keyboard';
  import type { StandardControlOutcome } from '../controls/model';
  import type { SessionViewState } from '../sessions/session-view-state.svelte';
  import { AppState } from './app-state.svelte';
  import { applyTheme } from './theme.svelte';
  import { setAppState } from './app-context';
  import { startupNavigation } from './route';

  const startup = startupNavigation(
    window.location.hash,
    window.location.search,
  );
  if (startup.consumeQuery)
    window.history.replaceState(
      null,
      '',
      `${window.location.pathname}${startup.hash}`,
    );
  const appState = new AppState(startup.hash);
  setAppState(appState);
  const webViews = new WebViewCatalog();
  const installationScope = { kind: 'installation' } as const;
  provideWebViewCatalog(webViews);

  let fullscreenIsAvailable = $state(fullscreenAvailable());
  let fullscreenIsActive = $state(fullscreenActive());
  let headerHeight = $state(0);
  let newSessionOpen = $state(false);
  let pendingNewSessionDirectory = $state<string | null>(null);
  let newSessionSeed = $state<NewSessionSeed | null>(null);
  let newSessionDirectory = $state('');
  let handledNewSessionRequest = $state(0);
  let wakeWanted = $state(false);
  const wakeLock = new WakeLockController((wanted) => {
    wakeWanted = wanted;
  });
  const BUSY_STATUSES = new Set([
    'thinking',
    'working',
    'executing',
    'awaiting_background',
  ]);
  const ESCAPE_GESTURE_MILLISECONDS = 450;
  let escapeTimer: ReturnType<typeof setTimeout> | null = null;
  let lastBusyEscape = 0;

  $effect(() => {
    const session = appState.activeSession?.session;
    if (
      appState.inSession &&
      session &&
      !appState.harnessEnabled(session.harness)
    )
      appState.navigate({ kind: 'list' }, true);
  });

  function readHash(): void {
    appState.readHash(window.location.hash);
  }

  function showList(): void {
    appState.navigate({ kind: 'list' });
  }

  function showStats(): void {
    appState.navigate({ kind: 'stats' });
  }

  function showSettings(): void {
    appState.navigate({ kind: 'settings' });
  }

  $effect.pre(() => {
    applyTheme(appState.theme.current);
  });

  async function toggleTheme(): Promise<void> {
    try {
      await appState.theme.toggle();
    } catch (error) {
      appState.showToast(
        'ask',
        'Could not save the theme',
        errorMessage(error),
      );
    }
  }

  function toggleNotifications(): void {
    void appState.setNotificationsEnabled(!appState.notificationsEnabled);
  }

  function openNewSession(workingDirectory = ''): void {
    if (
      appState.applicationState !== 'ready' ||
      appState.harnessState !== 'ready'
    ) {
      pendingNewSessionDirectory = workingDirectory;
      return;
    }
    if (!appState.canLaunch) {
      showSettings();
      return;
    }
    newSessionDirectory = workingDirectory;
    newSessionSeed = null;
    newSessionOpen = true;
  }

  function requestBrowserNotifications(): void {
    void appState.requestBrowserNotifications();
  }

  function toggleWakeLock(): void {
    void wakeLock.toggle();
  }

  function launch(
    input: LaunchInput,
    display: LaunchDisplay,
    retry: NewSessionSeed,
  ): void {
    newSessionOpen = false;
    void appState.beginLaunch(input, display, retry);
  }

  $effect(() => {
    if (appState.route.kind !== 'launching') return;
    const current = appState.pendingLaunch;
    // A reload cannot restore a local launch. Discovery still owns its session.
    if (current === null) {
      appState.navigate({ kind: 'list' }, true);
      return;
    }
    if (current.failure === null || !current.retry || newSessionOpen) return;
    newSessionSeed = {
      ...current.retry,
      failure: current.failure,
      followUp: current.draft,
    };
    newSessionDirectory = current.retry.workingDirectory;
    appState.launches.delete(current.id);
    appState.navigate({ kind: 'list' }, true);
    newSessionOpen = true;
  });

  async function requestFullscreen(): Promise<void> {
    try {
      await toggleFullscreen();
    } finally {
      fullscreenIsActive = fullscreenActive();
    }
  }

  function readFullscreen(): void {
    fullscreenIsAvailable = fullscreenAvailable();
    fullscreenIsActive = fullscreenActive();
  }

  // Record the actual top edge on devices with system controls above the page.
  $effect(() => {
    if (!headerHeight || navigator.maxTouchPoints < 1) return;
    const top = document.getElementById('top');
    if (!top) return;
    appState.audit.record(null, 'layout.header', {
      standalone: window.matchMedia('(display-mode: standalone)').matches,
      width: window.innerWidth,
      height: window.innerHeight,
      viewport_top: window.visualViewport?.offsetTop ?? null,
      header_top: top.getBoundingClientRect().top,
      header_height: headerHeight,
      padding_top: getComputedStyle(top).paddingTop,
    });
  });

  onMount(() => {
    const controller = new AbortController();
    wakeLock.start();
    void appState.initialize(controller.signal);
    webViews.follow(controller.signal);
    if (startup.openNewSession)
      setTimeout(() => {
        openNewSession();
      }, 0);
    return () => {
      controller.abort();
      if (escapeTimer !== null) clearTimeout(escapeTimer);
      wakeLock.destroy();
      appState.destroy();
    };
  });

  $effect(() => {
    if (
      pendingNewSessionDirectory !== null &&
      appState.applicationState === 'ready' &&
      appState.harnessState === 'ready'
    ) {
      const workingDirectory = pendingNewSessionDirectory;
      pendingNewSessionDirectory = null;
      openNewSession(workingDirectory);
    }
  });

  $effect(() => {
    document.body.classList.toggle('in-session', appState.inSession);
    document.body.classList.toggle('fs-on', fullscreenIsActive);
    document.addEventListener('webkitfullscreenchange', readFullscreen);

    return () => {
      document.body.classList.remove('in-session', 'fs-on');
      document.removeEventListener('webkitfullscreenchange', readFullscreen);
    };
  });

  $effect(() => {
    const request = appState.newSessionRequest;
    if (request === null || request.sequence === handledNewSessionRequest)
      return;
    handledNewSessionRequest = request.sequence;
    openNewSession(request.workingDirectory);
  });

  function globalKeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented || handleReadlineKey(event)) return;
    if (
      event.ctrlKey &&
      event.code === 'KeyQ' &&
      !event.shiftKey &&
      !event.altKey &&
      !event.metaKey
    ) {
      const view = appState.activeSession;
      if (view === null) return;
      event.preventDefault();
      if (
        event.repeat ||
        event.isComposing ||
        newSessionOpen ||
        view.rewindPicking ||
        sessionMenuOpen() ||
        document.querySelector(
          'dialog[open], [role="dialog"], [role="alertdialog"]',
        ) ||
        (event.target instanceof Element &&
          event.target.closest(
            'input, select, textarea:not(.cinput), [contenteditable]',
          ))
      )
        return;
      if (!view.hasUnsentInput) view.closeFromKeyboard?.();
      return;
    }
    if (
      event.ctrlKey &&
      event.shiftKey &&
      !event.altKey &&
      !event.metaKey &&
      (event.code === 'ArrowLeft' || event.code === 'ArrowRight')
    ) {
      event.preventDefault();
      const current =
        appState.route.kind === 'session' ? appState.route.sessionId : null;
      const next = cycleLiveSession(
        appState.sessions,
        current,
        event.code === 'ArrowRight' ? 1 : -1,
      );
      if (next !== null && next !== current)
        appState.navigate({ kind: 'session', sessionId: next, tab: 'mirror' });
      return;
    }
    if (event.key !== 'Escape' || newSessionOpen) return;
    const view = appState.activeSession;
    if (view?.live !== true) return;
    if (sessionMenuOpen()) {
      view.dismissMenus();
      return;
    }
    if (view.rewindPicking) {
      view.setRewindPicking(false);
      return;
    }
    escapeGesture(view);
  }

  function sessionMenuOpen(): boolean {
    return (
      document.querySelector('.nsdropmenu, .rename-menu, .rwmenu') !== null
    );
  }

  function escapeGesture(view: SessionViewState): void {
    const status = view.leadActor?.status ?? '';
    if (status === 'awaiting_attention') {
      clearEscapeTimer();
      appState.showToast(
        'done',
        'a question is waiting',
        'answer it in the card above — Esc would decline it',
      );
      return;
    }
    if (BUSY_STATUSES.has(status)) {
      const now = Date.now();
      if (now - lastBusyEscape < ESCAPE_GESTURE_MILLISECONDS) return;
      lastBusyEscape = now;
      if (view.capabilities?.interrupt === true)
        void interruptFromKeyboard(view);
      return;
    }
    if (escapeTimer !== null) {
      clearEscapeTimer();
      if (view.capabilities?.rewind === true) rewindFromKeyboard(view);
      return;
    }
    escapeTimer = setTimeout(() => {
      escapeTimer = null;
    }, ESCAPE_GESTURE_MILLISECONDS);
  }

  function clearEscapeTimer(): void {
    if (escapeTimer === null) return;
    clearTimeout(escapeTimer);
    escapeTimer = null;
  }

  async function interruptFromKeyboard(view: SessionViewState): Promise<void> {
    try {
      const result = await view.interruptTurn();
      showControlFailure('stop failed', result);
    } catch (error) {
      appState.showToast('ask', 'stop failed', errorMessage(error));
    }
  }

  function rewindFromKeyboard(view: SessionViewState): void {
    view.beginRewind();
  }

  function showControlFailure(
    heading: string,
    result: StandardControlOutcome,
  ): void {
    if (result.status === 'acknowledged') return;
    appState.showToast(
      'ask',
      heading,
      result.reason ?? 'the session did not confirm the action',
    );
  }

  function errorMessage(error: unknown): string {
    return error instanceof Error ? error.message : String(error);
  }
</script>

<svelte:head>
  <title>baqylau</title>
</svelte:head>

<svelte:window onhashchange={readHash} />
<svelte:document
  onclick={import.meta.env.FINICKY_INSTALLED ? openWithFinicky : undefined}
  onfullscreenchange={readFullscreen}
  onkeydown={globalKeydown}
/>

<div class="sticky-header" bind:offsetHeight={headerHeight}>
  <header id="top" inert={newSessionOpen}>
    <a class="brand" href="#/" onclick={showList}>
      <BrandMark />
      <b>baqylau</b>
    </a>
    <div class="topright">
      <div id="sessact" class="topact" hidden={!appState.inSession}>
        {#if appState.inSession}
          {@const activeSession = appState.activeSession}
          {#if activeSession !== null}
            <!-- A new view starts the actions again, so an armed close or an
               open rename form of one session does not go to the next. -->
            {#key activeSession}
              <SessionActions view={activeSession} />
            {/key}
          {/if}
        {/if}
      </div>
      <ExtensionSlot
        slot="toolbar"
        scope={installationScope}
        label="extension actions"
      />
      <button
        id="statsbtn"
        class="ghost"
        type="button"
        title="stats"
        onclick={showStats}
      >
        ▦ stats
      </button>
      <button
        id="notifytoggle"
        class={['ghost', { off: !appState.notificationsEnabled }]}
        type="button"
        title={appState.notificationsEnabled
          ? 'All dashboard alerts ON — click to silence every session'
          : 'All dashboard alerts OFF — click to re-enable'}
        disabled={appState.notificationsBusy}
        onclick={toggleNotifications}
      >
        {appState.notificationsEnabled ? '◉ alerts' : '○ alerts off'}
      </button>
      {#if appState.updateAvailable}
        <button
          class="ghost"
          type="button"
          onclick={() => {
            window.location.reload();
          }}>Reload to update</button
        >
      {/if}
      {#if appState.route.kind === 'list'}
        {@const next = appState.theme.current === 'dark' ? 'Light' : 'Dark'}
        <button
          id="themebtn"
          class="ghost"
          type="button"
          title="Switch to {next.toLowerCase()} mode on all devices"
          aria-label="Switch to {next.toLowerCase()} mode"
          aria-disabled={appState.theme.busy ||
            appState.applicationState !== 'ready'}
          onclick={() => {
            if (appState.applicationState === 'ready') void toggleTheme();
          }}
        >
          <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
            <circle
              cx="8"
              cy="8"
              r="6.5"
              stroke="currentColor"
              stroke-width="1.5"
              fill="none"
            />
            <path d="M8 1.5a6.5 6.5 0 0 1 0 13Z" fill="currentColor" />
          </svg>
          {next}
        </button>
      {/if}
      <button
        id="settingsbtn"
        class="ghost"
        type="button"
        onclick={showSettings}>Settings</button
      >
      <button
        id="notifbtn"
        class="ghost"
        type="button"
        hidden={appState.browserNotificationPermission !== 'default'}
        onclick={requestBrowserNotifications}>enable notifications</button
      >
      <button
        id="wakebtn"
        class:on={wakeWanted}
        class="ghost"
        type="button"
        title={wakeWanted ? 'screen stays awake' : 'keep screen awake'}
        hidden={!wakeLock.available}
        onclick={toggleWakeLock}
      >
        <SunMark />
      </button>
      <button
        id="fsbtn"
        class="ghost"
        type="button"
        title={fullscreenIsActive ? 'exit fullscreen' : 'fullscreen'}
        hidden={!fullscreenIsAvailable}
        onclick={requestFullscreen}
      >
        ⛶
      </button>
      <span
        id="conn"
        class="dot"
        data-on={appState.connection === 'connected' ? '1' : '0'}
        title="event stream"
      ></span>
      <button
        id="newbtn"
        class="ghost"
        type="button"
        disabled={appState.applicationState !== 'ready' ||
          appState.harnessState !== 'ready'}
        onclick={() => {
          openNewSession();
        }}>+ session</button
      >
    </div>
  </header>
  <AttentionStrip />
</div>
<AccountUsageStrip />
<ExtensionSlot
  slot="status"
  scope={installationScope}
  label="extension status"
/>
<main
  id="view"
  style:--header-height={String(headerHeight) + 'px'}
  inert={newSessionOpen}
>
  {#if appState.route.kind === 'stats'}
    <StatsView />
  {:else if appState.route.kind === 'settings'}
    <ExtensionsSettings />
  {:else if appState.route.kind === 'extension-settings'}
    {#key appState.route.extensionId}
      <ExtensionSettingsPage route={appState.route} />
    {/key}
  {:else if appState.route.kind === 'launching'}
    {#if appState.pendingLaunch !== null}
      {#key appState.pendingLaunch.id}
        <StartingSession launch={appState.pendingLaunch} />
      {/key}
    {/if}
  {:else if appState.route.kind === 'session'}
    {#key `${appState.route.sessionId}:${appState.route.actorId ?? ''}`}
      <SessionView route={appState.route} />
    {/key}
  {:else if appState.route.kind === 'extension-page'}
    <ExtensionPage route={appState.route} />
  {:else if appState.route.kind === 'repository-page'}
    {#key appState.route.directory}
      <RepositoryPage route={appState.route} />
    {/key}
  {:else if appState.route.kind === 'not-found'}
    <div class="empty">route not found</div>
  {:else}
    <SessionListView />
  {/if}
</main>
<div id="modal" hidden={!newSessionOpen}>
  {#if newSessionOpen}
    <NewSessionModal
      {appState}
      seed={newSessionSeed}
      prefillWorkingDirectory={newSessionDirectory}
      onclose={() => {
        newSessionOpen = false;
      }}
      onlaunch={launch}
    />
  {/if}
</div>
<ToastStack
  notices={appState.toasts}
  ondismiss={(id: number, action: (() => void) | null) => {
    appState.dismissToast(id, action);
  }}
/>
