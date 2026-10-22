<script lang="ts">
  import { decidePlan, readPlanChoices } from '../../api/controls';
  import type { PlanChoice } from '../../controls/plan-choice';
  import type { PlanProposedEntry } from '../../entries/attention';
  import { markdownHtml } from '../../entries/markup';
  import TrustedHtml from '../../entries/TrustedHtml.svelte';
  import { newRequestId } from '../../shared/browser/identity';
  import { reportClientFailure } from '../../shared/browser/optimistic-action';
  import type { SessionViewState } from '../session-view-state.svelte';

  let { entry, view }: { entry: PlanProposedEntry; view: SessionViewState } =
    $props();

  let choices = $state<readonly PlanChoice[]>([]);
  // The view keeps the feedback: a tab switch ends this card.
  const feedback = $derived(
    view.planFeedback?.attentionId === entry.body.attentionId
      ? view.planFeedback.text
      : '',
  );
  let loading = $state(true);
  let pending = $state(false);
  let failure = $state<string | null>(null);

  $effect(() => {
    const capable = view.capabilities?.plan;
    const sessionId = view.sessionId;
    const attentionId = entry.body.attentionId;
    if (capable === undefined) return;
    if (!capable) {
      loading = false;
      return;
    }
    let cancelled = false;
    const stopped = (): boolean => cancelled;
    const wait = (): Promise<void> =>
      new Promise((resolve) => {
        setTimeout(resolve, 250);
      });
    const load = async (): Promise<void> => {
      while (!stopped()) {
        try {
          const result = await readPlanChoices(
            sessionId,
            newRequestId(),
            attentionId,
          );
          if (stopped()) return;
          // A read before the harness draws its plan dialog is indeterminate
          // and has no choices, so only an acknowledged read ends the wait.
          if (
            result.kind === 'plan-choices' &&
            result.status === 'acknowledged'
          ) {
            choices = result.choices;
            failure = null;
            loading = false;
            return;
          }
          if (result.status === 'rejected') {
            failure =
              result.reason ?? 'the session did not return plan choices';
            loading = false;
            return;
          }
        } catch (error) {
          if (stopped()) return;
          failure = error instanceof Error ? error.message : String(error);
        }
        await wait();
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  });

  async function submit(
    decision: string,
    submittedFeedback: string | null,
  ): Promise<void> {
    if (pending) return;
    pending = true;
    failure = null;
    const requestId = newRequestId();
    view.showPendingAction(
      'plan',
      entry.body.attentionId,
      submittedFeedback === null ? null : submittedFeedback.length,
    );
    try {
      const result = await decidePlan(
        view.sessionId,
        requestId,
        entry.body.attentionId,
        decision,
        submittedFeedback,
      );
      if (result.status !== 'acknowledged') {
        view.dropPendingAction('plan', entry.body.attentionId, result.status);
        failure = result.reason ?? 'the session did not confirm the decision';
        pending = false;
      }
    } catch (error) {
      view.dropPendingAction('plan', entry.body.attentionId, 'plan-failed');
      reportClientFailure(
        view.sessionId,
        'plan',
        error,
        submittedFeedback === null ? null : submittedFeedback.length,
      );
      failure = error instanceof Error ? error.message : String(error);
      pending = false;
    }
  }

  function decide(choice: PlanChoice): void {
    void submit(choice.digit, choice.feedback ? feedback : null);
  }

  function changeFeedback(text: string): void {
    view.planFeedback = { attentionId: entry.body.attentionId, text };
  }

  function discuss(): void {
    void submit('dismiss', null);
  }
</script>

<div class="planwrap">
  <div class:pending class="plancard">
    <div class="planhead">
      <div class="plantitle">
        {view.harness?.displayName ?? 'the agent'} proposes a plan
      </div>
      <button
        class="planchat"
        type="button"
        disabled={pending}
        onclick={discuss}>chat about this</button
      >
    </div>
    <div class="planbody md">
      <TrustedHtml html={markdownHtml(entry.body.plan.text)} />
    </div>
    {#if loading}
      <div class="plandim">loading decisions…</div>
    {:else}
      <div class="planbtns">
        {#each choices as choice (choice.digit)}
          <button
            class="planopt"
            type="button"
            disabled={pending}
            onclick={() => {
              decide(choice);
            }}>{choice.label}</button
          >
        {/each}
      </div>
      {#if choices.some((choice) => choice.feedback)}
        <div class="planfb">
          <input
            bind:value={() => feedback, changeFeedback}
            class="askother"
            placeholder="feedback for requested changes…"
          />
        </div>
      {/if}
    {/if}
    {#if failure !== null}<div class="plandim" role="alert">{failure}</div>{/if}
  </div>
</div>
