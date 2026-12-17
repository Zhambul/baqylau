<script lang="ts">
  import type { DeferredResult } from './deferred-result.svelte';
  import { ansiHtml } from './markup';
  import RenderedText from './RenderedText.svelte';

  let { result, status }: { result: DeferredResult; status?: string } =
    $props();

  $effect(() => {
    void result.load();
  });
</script>

{#if result.failed}
  <div class="empty" role="alert">
    Could not load output.
    <button
      type="button"
      onclick={() => {
        result.retry();
      }}>Retry</button
    >
  </div>
{:else if result.text === null}
  <div class="empty" role="status">Loading output…</div>
{:else if status === undefined}
  <pre>{result.text}</pre>
{:else}
  <pre class="opo"><RenderedText
      text={[status, result.text].filter(Boolean).join('\n')}
      render={ansiHtml}
    /></pre>
{/if}
