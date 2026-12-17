<script lang="ts">
  import { readInsights } from '../../api/insights';
  import { minuteClock } from '../../shared/browser/minute-clock';
  import { timeAgo } from '../../shared/format';
  import type { ApplicationInsights } from '../model';
  import ContributionHeatmap from './ContributionHeatmap.svelte';
  import ProjectCard from './ProjectCard.svelte';
  import PulseSection from './PulseSection.svelte';
  import PunchChart from './PunchChart.svelte';

  let insights = $state.raw<ApplicationInsights | null>(null);
  let failed = $state(false);
  let visible = $state(!document.hidden);

  $effect(() => {
    if (!visible) return;
    minuteClock();
    const controller = new AbortController();
    void readInsights(controller.signal)
      .then((value) => {
        if (controller.signal.aborted) return;
        insights = value;
        failed = false;
      })
      .catch(() => {
        if (!controller.signal.aborted) failed = true;
      });
    return () => {
      controller.abort();
    };
  });
</script>

<svelte:document
  onvisibilitychange={() => {
    visible = !document.hidden;
  }}
/>

<div class="stats">
  {#if insights === null}
    <div class="empty">
      {failed ? 'stats could not be loaded' : 'loading stats…'}
    </div>
  {:else if insights.totalSessionCount === 0}
    <div class="empty">
      {failed ? 'stats could not be loaded' : 'no sessions recorded yet'}
    </div>
  {:else}
    {@const today = new Date(insights.localDate + 'T12:00:00')}
    <div class="statstop">
      <h1 class="statsh1">Insights</h1>
      <div class="statssub">
        <span
          >{insights.totalSessionCount} session{insights.totalSessionCount === 1
            ? ''
            : 's'} all-time</span
        >
        {#if insights.generatedAt > 0}
          <span class="statsgen"
            >updated {timeAgo(insights.generatedAt, minuteClock())}</span
          >
        {/if}
        {#if failed}<span>Update failed</span>{/if}
      </div>
    </div>
    <PulseSection {insights} />
    <ContributionHeatmap rows={insights.dailySessions} {today} />
    <PunchChart rows={insights.hourlySessions} />
    {#if insights.projects.length > 0}
      <section class="stsec">
        <h2>Projects · all time</h2>
        <div class="projcards">
          {#each insights.projects as project (project.workingDirectory)}
            <ProjectCard {project} {today} />
          {/each}
        </div>
      </section>
    {/if}
  {/if}
</div>
