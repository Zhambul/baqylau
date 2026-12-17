<script lang="ts">
  import {
    ansiHtml,
    markdownHtml,
    plainTextHtml,
    sourceHtml,
    unifiedDiffHtml,
  } from './markup';
  import type { PresentationBody } from './presentation';
  import RenderedText from './RenderedText.svelte';
  import ShellResult from './ShellResult.svelte';

  let { body }: { body: PresentationBody } = $props();
</script>

{#if body.kind === 'content'}
  <div class="md">
    <RenderedText
      text={body.content.text}
      render={body.content.mediaType === 'text/markdown'
        ? markdownHtml
        : plainTextHtml}
    />
  </div>
{:else if body.kind === 'shell-result'}
  <ShellResult result={body.result} status={body.status} />
{:else if body.kind === 'ansi'}
  <pre class="opo"><RenderedText text={body.text} render={ansiHtml} /></pre>
{:else if body.kind === 'source'}
  <RenderedText text={body.text} path={body.path} render={sourceHtml} />
{:else if body.kind === 'diff'}
  <RenderedText text={body.text} path={body.path} render={unifiedDiffHtml} />
{:else if body.kind === 'answers'}
  {#if body.answers.length > 0}
    <div class="ansqa">
      {#each body.answers as answer (answer.questionId)}
        <div class="ansq">
          <div class="ansqh">
            <span class="ansqt">{answer.question}</span>
          </div>
          <div class="ansvs">
            {#if answer.labels.length === 0}
              <span class="ansv none">—</span>
            {:else}
              {#each answer.labels as label (label)}
                <span class="ansv">{label}</span>
              {/each}
            {/if}
          </div>
        </div>
      {/each}
    </div>
  {:else}
    <div class="md"><p>{body.feedback ?? '—'}</p></div>
  {/if}
{:else if body.kind === 'plan-resolution'}
  <div class="md">
    {#if body.edited}<span class="pedit">edited before approval</span>{/if}
    {#if body.feedback !== null}
      <RenderedText text={body.feedback} render={markdownHtml} />
    {/if}
  </div>
{:else if body.kind === 'skill'}
  <div class="skill-body">
    {#if body.arguments !== null}
      <div class="skill-section-label">Arguments</div>
      <div class="md">
        <RenderedText text={body.arguments.text} render={plainTextHtml} />
      </div>
    {/if}
    {#if body.output !== null}
      <div class="skill-section-label">Output</div>
      <div class="md">
        <RenderedText
          text={body.output.text}
          render={body.output.mediaType === 'text/markdown'
            ? markdownHtml
            : plainTextHtml}
        />
      </div>
    {/if}
  </div>
{/if}

<style>
  .skill-section-label {
    margin: 0.55rem 0 0.2rem;
    color: var(--green);
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }

  .skill-section-label:first-child {
    margin-top: 0;
  }
</style>
