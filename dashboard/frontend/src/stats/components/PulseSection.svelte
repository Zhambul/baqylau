<script lang="ts">
  import { cost, costLabel, costNote, tokenCount } from '../format';
  import type { ApplicationInsights, InsightWindow } from '../model';

  type WindowKey = 'lastSevenDays' | 'lastThirtyDays' | 'allTime';

  const WINDOWS = [
    { key: 'lastSevenDays', label: '7 days' },
    { key: 'lastThirtyDays', label: '30 days' },
    { key: 'allTime', label: 'all time' },
  ] as const;

  let { insights }: { insights: ApplicationInsights } = $props();
  let selected = $state<WindowKey>('lastSevenDays');
  const period = $derived<InsightWindow>(insights[selected]);
  const maximum = $derived(
    Math.max(0, ...period.projects.map((project) => project.sessionCount)),
  );

  function barWidth(count: number): string {
    return maximum === 0 ? '0%' : `${String((count / maximum) * 100)}%`;
  }
</script>

<section class="stsec">
  <div class="sthead">
    <h2>Pulse</h2>
    <div class="pulsebtns">
      {#each WINDOWS as choice (choice.key)}
        <button
          aria-pressed={selected === choice.key}
          class:on={selected === choice.key}
          class="pbtn"
          type="button"
          onclick={() => {
            selected = choice.key;
          }}>{choice.label}</button
        >
      {/each}
    </div>
  </div>
  <div class="statgrid" aria-live="polite">
    <div class="sttile">
      <div class="stval">{period.sessionCount}</div>
      <div class="stlbl">sessions</div>
    </div>
    <div class="sttile">
      <div class:pos={period.activeSessionCount > 0} class="stval">
        {period.activeSessionCount}
      </div>
      <div class="stlbl">open in terminal</div>
    </div>
    <div class="sttile">
      <div class="stval">{period.finishedSessionCount}</div>
      <div class="stlbl">ended</div>
    </div>
    <div class="sttile">
      <div class="stval gold">{tokenCount(period.tokenCount)}</div>
      <div class="stlbl">tokens</div>
    </div>
    <div class="sttile">
      <div class="stval cost">{cost(period)}</div>
      <div class="stlbl">
        {costLabel(period)}
      </div>
    </div>
    {#if period.errorCount > 0}
      <div class="sttile">
        <div class="stval neg">{period.errorCount}</div>
        <div class="stlbl">logged errors</div>
      </div>
    {/if}
  </div>
  <p class="scope">
    {period.sessionsWithTokens} of {period.sessionCount} session{period.sessionCount ===
    1
      ? ''
      : 's'} that started in this period reported tokens.
    {costNote(period)}
  </p>
  {#if period.projects.length > 0}
    <div class="pbars">
      {#each period.projects as project (project.workingDirectory)}
        <div class="pbrow">
          <span class="pbname" title={project.workingDirectory}
            >{project.name}</span
          >
          <span class="pbtrack"
            ><span class="pbfill" style:width={barWidth(project.sessionCount)}
            ></span></span
          >
          <span class="pbval">{project.sessionCount}</span>
        </div>
      {/each}
    </div>
  {/if}
</section>

<style>
  .statgrid {
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr));
  }

  .sttile {
    container-type: inline-size;
    padding-inline: 12px;
  }

  .stval {
    font-size: min(24px, 13cqi);
    font-variant-numeric: tabular-nums;
  }

  .scope {
    color: var(--dim);
    font-size: 12px;
    margin: 10px 0 0;
  }
</style>
