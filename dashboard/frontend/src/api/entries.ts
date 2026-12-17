import type { ActorId, SessionId } from '../app/domain-ids';
import type { components } from './generated/schema';
import type { EntryPage } from '../entries/model';
import { apiClient, execute } from './client';
import { translateEntryPage } from './translators/entries';

export type EntryPageRequest = {
  readonly actorId?: ActorId | null;
  readonly includeShellResults?: boolean;
  readonly at?: number;
  readonly before?: number;
  readonly limit: number;
  readonly signal?: AbortSignal;
};

export async function readEntryPage(
  sessionId: SessionId,
  request: EntryPageRequest,
): Promise<EntryPage> {
  const wire = await execute(() =>
    apiClient.GET('/sessionData/{session_id}/entries', {
      params: {
        path: { session_id: sessionId },
        query: {
          ...(request.at === undefined ? {} : { at: request.at }),
          ...(request.before === undefined ? {} : { before: request.before }),
          limit: request.limit,
          ...(request.actorId == null ? {} : { actor_id: request.actorId }),
          include_shell_results: request.includeShellResults ?? false,
        },
      },
      ...(request.signal === undefined ? {} : { signal: request.signal }),
    }),
  );
  return historyPage(sessionId, wire, request.signal);
}

export function historyPage(
  sessionId: SessionId,
  wire: components['schemas']['EntryPageResponse'],
  signal?: AbortSignal,
): EntryPage {
  return translateEntryPage(wire, async (id) => {
    const result = await execute(() =>
      apiClient.GET('/sessionData/{session_id}/shell-result', {
        params: { path: { session_id: sessionId }, query: { entry_id: id } },
        ...(signal === undefined ? {} : { signal }),
      }),
    );
    return result.text;
  });
}
