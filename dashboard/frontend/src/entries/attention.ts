import type { Entry } from './model';

export type QuestionAskedEntry = Extract<
  Entry,
  { readonly type: 'question_asked' }
>;
export type PlanProposedEntry = Extract<
  Entry,
  { readonly type: 'plan_proposed' }
>;

export type PendingAttention = {
  readonly question: QuestionAskedEntry | null;
  readonly plan: PlanProposedEntry | null;
};

export function pendingAttention(entries: readonly Entry[]): PendingAttention {
  const openQuestions = new Map<string, QuestionAskedEntry>();
  const openPlans = new Map<string, PlanProposedEntry>();
  for (const entry of [...entries].reverse()) {
    switch (entry.type) {
      case 'question_asked':
        openQuestions.set(entry.body.attentionId, entry);
        break;
      case 'question_answered':
        openQuestions.delete(entry.body.attentionId);
        break;
      case 'plan_proposed':
        openPlans.set(entry.body.attentionId, entry);
        break;
      case 'plan_resolved':
        openPlans.delete(entry.body.attentionId);
        break;
      case 'turn_finished':
        // The same rule as `pending_attention` in domain/entries.py: a
        // question cannot outlive the turn of its actor, and only an aborted
        // turn ends a plan.
        closeActor(openQuestions, entry.actorId);
        if (entry.body.state === 'aborted')
          closeActor(openPlans, entry.actorId);
        break;
      default:
        break;
    }
  }
  return {
    question: [...openQuestions.values()].at(-1) ?? null,
    plan: [...openPlans.values()].at(-1) ?? null,
  };
}

function closeActor(
  open: Map<string, { readonly actorId: string }>,
  actorId: string,
): void {
  for (const [attentionId, entry] of open)
    if (entry.actorId === actorId) open.delete(attentionId);
}
