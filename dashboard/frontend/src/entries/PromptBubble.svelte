<script lang="ts">
  import type { Snippet } from 'svelte';

  import PresentationBody from './PresentationBody.svelte';
  import type { PresentationBody as Body } from './presentation';

  let {
    body,
    status,
    extraClass = '',
    children,
  }: {
    body: Body | string;
    status: 'pending' | 'queued' | 'sent' | 'delivered';
    extraClass?: string;
    children?: Snippet;
  } = $props();

  const labels = {
    pending: 'Waiting for confirmation',
    sent: 'Sent',
    delivered: 'Delivered to the session',
  };
</script>

<div
  class={['msg', 'prompt', extraClass]}
  class:pending={status === 'pending'}
  class:queued={status === 'queued'}
  data-item-group="messages"
  role="group"
  aria-label="You"
>
  {#if typeof body === 'string'}
    <div class="md"><p class="plain-text">{body}</p></div>
  {:else}
    <PresentationBody {body} />
  {/if}
  {#if status === 'queued'}
    <span class="qbadge">⧗ queued</span>
  {:else}
    <span
      class="delivery"
      role="img"
      aria-label={labels[status]}
      title={labels[status]}
    >
      <svg
        viewBox="0 0 20 16"
        fill="none"
        stroke="currentColor"
        stroke-width="1.7"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        {#if status === 'pending'}
          <circle cx="10" cy="8" r="6" />
          <path d="M10 4.5V8l2.5 1.5" />
        {:else if status === 'sent'}
          <path d="m4 8 4 4 8-9" />
        {:else}
          <path d="m1 8 4 4 8-9" />
          <path d="m9 10 2 2 8-9" />
        {/if}
      </svg>
    </span>
  {/if}
  {@render children?.()}
</div>
