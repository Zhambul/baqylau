<script lang="ts">
  import type { EscapedHtml } from './markup';
  import TrustedHtml from './TrustedHtml.svelte';

  let {
    text,
    path = '',
    render,
  }: {
    text: string;
    path?: string;
    render: (text: string, path: string) => EscapedHtml;
  } = $props();

  // Each live row gives every feed row a new body with the same text. These
  // values stay equal, so the markup of an old row is not made again.
  const source = $derived(text);
  const sourcePath = $derived(path);
  const renderer = $derived(render);
  const html = $derived(renderer(source, sourcePath));
</script>

<TrustedHtml {html} />
