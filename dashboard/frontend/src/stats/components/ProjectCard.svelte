<script lang="ts">
  import { cost, costLabel, costNote, tokenCount } from '../format';
  import { sparklinePoints } from '../charts';
  import type { ProjectInsights } from '../model';

  let { project, today }: { project: ProjectInsights; today: Date } = $props();
  const points = $derived(sparklinePoints(project.dailySessions, today));
</script>

<div class="projcard">
  <div class="pchead">
    <span class="pcname" title={project.workingDirectory}>{project.name}</span>
    <span class="pcses"
      >{project.sessionCount} session{project.sessionCount === 1
        ? ''
        : 's'}</span
    >
  </div>
  <svg class="spark" viewBox="0 0 220 34" preserveAspectRatio="none">
    <title>Sessions per day for the last 90 days</title>
    {#if points.length > 0}
      <polyline {points} class="sparkline" fill="none"></polyline>
    {/if}
  </svg>
  <div class="statsrow">
    <span class="kv"
      ><span class="k">tokens</span><span class="v gold"
        >{tokenCount(project.tokenCount)}</span
      ></span
    >
    <span class="kv" title={costNote(project)}
      ><span class="k">{costLabel(project)}</span><span class="v cost"
        >{cost(project)}</span
      ></span
    >
    {#if project.errorCount > 0}
      <span class="kv"
        ><span class="k">⚠</span><span class="v neg">{project.errorCount}</span
        ></span
      >
    {/if}
  </div>
</div>
