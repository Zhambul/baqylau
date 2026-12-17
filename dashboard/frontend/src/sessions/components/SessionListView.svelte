<script lang="ts">
  import { SvelteSet } from 'svelte/reactivity';

  import { getAppState } from '../../app/app-context';
  import { formatRoute } from '../../app/route';
  import { directoryName } from '../derived';
  import { groupSessions } from '../grouping';
  import SessionCard from './SessionCard.svelte';

  const FOLD_KINDS = ['parked', 'archived'] as const;
  const appState = getAppState();
  const openFolds = new SvelteSet<string>();
  const launches = $derived(
    [...appState.launches.values()].filter(
      (launch) =>
        launch.retry !== null && appState.harnessEnabled(launch.input.harness),
    ),
  );
  const groups = $derived(
    groupSessions(
      appState.sessions,
      appState.hiddenDirectories,
      Date.now() / 1000,
      launches,
    ),
  );

  function foldKey(directory: string, kind: 'parked' | 'archived'): string {
    return `${directory}|${kind}`;
  }

  function toggleFold(directory: string, kind: 'parked' | 'archived'): void {
    const key = foldKey(directory, kind);
    if (openFolds.has(key)) {
      openFolds.delete(key);
    } else {
      openFolds.add(key);
    }
  }

  function foldOpen(directory: string, kind: 'parked' | 'archived'): boolean {
    return openFolds.has(foldKey(directory, kind));
  }

  function sessionCount(count: number): string {
    return `${String(count)} ${count === 1 ? 'session' : 'sessions'}`;
  }
</script>

{#if appState.listState === 'loading' && launches.length === 0}
  <div class="waiting">loading sessions…</div>
{:else if appState.listState === 'failed' && appState.sessions.length === 0 && launches.length === 0}
  <div class="empty">sessions could not be loaded</div>
{:else if appState.sessions.length === 0 && launches.length === 0}
  <div class="empty">no sessions recorded yet</div>
{:else}
  {#each groups as group (group.projectDirectory)}
    {@const activeCount = group.active.length + group.launches.length}
    <div class="dirhead">
      <span class="dirname"
        >{directoryName(group.projectDirectory) || 'no project'}</span
      >
      {#if group.projectDirectory.length > 0}
        <span class="dirpath">{group.projectDirectory}</span>
      {/if}
      <span class="dircount">{sessionCount(group.count)}</span>
      {#if group.projectDirectory.length > 0}
        <button
          class="dirnew"
          type="button"
          title={`new session in ${group.projectDirectory}`}
          onclick={() => {
            appState.requestNewSession(group.projectDirectory);
          }}>+</button
        >
      {/if}
      <button
        class="dirhide"
        type="button"
        disabled={activeCount > 0}
        title={activeCount > 0
          ? `can't hide — ${String(activeCount)} ${activeCount === 1 ? 'active session' : 'active sessions'} here`
          : group.projectDirectory.length > 0
            ? 'hide this directory from the list (re-appears when a new session starts here)'
            : 'hide the projectless sessions from the list (re-appears when a new one starts)'}
        onclick={() => {
          void appState.hideWorkingDirectory(group.projectDirectory);
        }}>✕</button
      >
    </div>
    {#if activeCount > 0}
      <div class="sgrid">
        {#each group.launches as launch (launch.id)}
          {@const state =
            launch.failure === null ? 'thinking' : 'awaiting_attention'}
          <a
            class="scard"
            data-tab={state}
            href={formatRoute({ kind: 'launching', launchId: launch.id })}
          >
            <div class="proj">{directoryName(launch.directory)}</div>
            <div class="sessionId">
              {launch.display.prompt || launch.directory}
            </div>
            <div class="row">
              <span class="badge" data-tab={state}
                ><span class="st"></span>{launch.status}</span
              >
              <span>{launch.display.toolLabel}</span>
              <span>{launch.display.model}</span>
              <span>{launch.display.effort}</span>
            </div>
          </a>
        {/each}
        {#each group.active as snapshot (snapshot.session.sessionId)}
          <SessionCard {snapshot} />
        {/each}
      </div>
    {/if}
    {#each FOLD_KINDS as kind (kind)}
      {@const rows = group[kind]}
      {#if rows.length > 0}
        <button
          class:open={foldOpen(group.projectDirectory, kind)}
          class="fold"
          type="button"
          onclick={() => {
            toggleFold(group.projectDirectory, kind);
          }}
        >
          {foldOpen(group.projectDirectory, kind) ? '▾' : '▸'}
          {kind} · {rows.length}
        </button>
        {#if foldOpen(group.projectDirectory, kind)}
          <div class="sgrid folded">
            {#each rows as snapshot (snapshot.session.sessionId)}
              <SessionCard {snapshot} />
            {/each}
          </div>
        {/if}
      {/if}
    {/each}
  {/each}
{/if}
