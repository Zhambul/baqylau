<script lang="ts">
  import { onMount } from 'svelte';
  import { SESSION_TABS } from '../app/route';
  import PromptBubble from '../entries/PromptBubble.svelte';
  import { directoryName } from '../sessions/derived';
  import { autoGrow } from '../shared/browser/auto-grow';
  import type { Launch } from './launch.svelte';

  let { launch }: { launch: Launch } = $props();
  onMount(() => {
    const frame = requestAnimationFrame(() => {
      launch.record('visible');
    });
    return () => {
      cancelAnimationFrame(frame);
    };
  });
</script>

<div class="shead" data-tab="thinking">
  <div class="l1">
    <span class="proj">{directoryName(launch.directory)}</span>
    <span class="badge" data-tab="thinking" role="status"
      ><span class="st"></span>{launch.status}</span
    >
    <span class="sessionId">{launch.directory}</span>
  </div>
  <div class="statsrow">
    <span>{launch.display.toolLabel}</span>
    {#if launch.display.model}<span class="amodel">{launch.display.model}</span
      >{/if}
    {#if launch.display.effort}<span class="amodel"
        >{launch.display.effort}</span
      >{/if}
    {#if launch.display.account}<span>{launch.display.account}</span>{/if}
  </div>
</div>
<nav class="tabs" aria-label="session views">
  {#each SESSION_TABS as tab (tab)}
    <span class:on={tab === 'mirror'} aria-disabled="true">{tab}</span>
  {/each}
</nav>
<div class="stream">
  {#if launch.display.prompt || launch.input.attachments.length}
    <PromptBubble body={launch.display.prompt} status="pending">
      {#each launch.input.attachments as attachment (attachment.localPath)}
        <span class="amodel">{attachment.displayName}</span>
      {/each}
    </PromptBubble>
  {/if}
</div>
<div class="composer-dock">
  <div class="composer" role="group" aria-label="message composer">
    <textarea
      bind:value={launch.draft}
      use:autoGrow={launch.draft}
      class="cinput"
      rows="1"
      aria-label="message"
      placeholder="Write a draft while the session starts…"></textarea>
    <button class="csend" type="button" disabled>send</button>
  </div>
</div>
