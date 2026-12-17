<script lang="ts">
  import { onDestroy } from 'svelte';

  import { duration } from '../shared/format';
  import type { RunSummary } from './feed-model';

  let { summary, ontoggle }: { summary: RunSummary; ontoggle: () => void } =
    $props();

  let now = $state(Date.now() / 1_000);
  let timer: ReturnType<typeof setInterval> | null = null;

  $effect(() => {
    if (summary.running && summary.anchor > 0) {
      timer ??= setInterval(() => {
        now = Date.now() / 1_000;
      }, 1_000);
    } else if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
  });

  onDestroy(() => {
    if (timer !== null) clearInterval(timer);
  });
</script>

<button
  class="vsum"
  aria-expanded={summary.open}
  data-open={summary.open ? '1' : '0'}
  type="button"
  onclick={ontoggle}
>
  <span
    class:bad={summary.bad && !summary.running}
    class:done={!summary.bad && !summary.running}
    class="vdot"
  ></span>
  <span class="vtext">
    {#each summary.fragments as fragment, index (fragment.key)}
      <span class="vfragment">
        {fragment.verb} <b>{fragment.count}</b>
        {fragment.count === 1
          ? fragment.singular
          : fragment.plural}{#if fragment.key === 'file_change'}
          {#if summary.linesAdded > 0}<span class="dadd"
              >+{summary.linesAdded}</span
            >{/if}
          {#if summary.linesRemoved > 0}<span class="drem"
              >−{summary.linesRemoved}</span
            >{/if}
        {/if}{#if index < summary.fragments.length - 1},{:else if summary.running}…{/if}
      </span>
    {/each}
  </span>
  {#if summary.running && now - summary.anchor >= 2}
    <span class="vtimer">· {duration(now - summary.anchor)}</span>
  {/if}
  <span class="vcaret" aria-hidden="true">{summary.open ? '▾' : '▸'}</span>
</button>

<style>
  button.vsum {
    width: 100%;
    border: 0;
    background: transparent;
    text-align: left;
  }

  button.vsum[data-open='1'] {
    background: var(--panel);
  }

  .dadd,
  .drem {
    margin-left: 5px;
  }
</style>
