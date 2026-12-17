import type { EntryPage } from '../entries/model';
import { historyPage } from './entries';
import type { ActorId, SessionId } from '../app/domain-ids';
import type { SessionList, SessionSnapshot } from '../sessions/model';
import { apiClient, execute, HttpFailure } from './client';
import {
  translateSessionList,
  translateSessionSnapshot,
} from './translators/session-data';

export async function readSessionList(
  signal?: AbortSignal,
): Promise<SessionList> {
  const wire = await execute(() =>
    apiClient.GET('/sessionData', {
      params: { query: { include_repository: false } },
      ...(signal === undefined ? {} : { signal }),
    }),
  );
  return translateSessionList(wire);
}

export async function readSessionDirectories(
  signal?: AbortSignal,
): Promise<readonly string[]> {
  return execute(() =>
    apiClient.GET('/sessionData/directories', {
      ...(signal === undefined ? {} : { signal }),
    }),
  );
}

export async function readSession(
  id: SessionId,
  signal?: AbortSignal,
  pageSize?: number,
  actorId?: ActorId,
): Promise<SessionSnapshot & { firstPage?: EntryPage }> {
  if (pageSize !== undefined) {
    try {
      const view = await execute(() =>
        apiClient.GET('/sessionData/{session_id}/view', {
          params: {
            path: { session_id: id },
            query: {
              limit: pageSize,
              ...(actorId === undefined
                ? { lead_only: true }
                : { actor_id: actorId }),
              include_shell_results: false,
            },
          },
          ...(signal === undefined ? {} : { signal }),
        }),
      );
      return {
        ...translateSessionSnapshot(view.snapshot),
        firstPage: historyPage(id, view.page, signal),
      };
    } catch (error) {
      // A browser with a new bundle can reach an older daemon during a restart.
      if (!(error instanceof HttpFailure) || error.status !== 404) throw error;
    }
  }
  const wire = await execute(() =>
    apiClient.GET('/sessionData/{session_id}', {
      params: {
        path: { session_id: id },
        query: { include_repository: false },
      },
      ...(signal === undefined ? {} : { signal }),
    }),
  );
  return translateSessionSnapshot(wire);
}
