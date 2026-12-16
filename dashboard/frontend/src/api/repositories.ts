import type { SessionId } from '../app/domain-ids';
import type { SessionSnapshot } from '../sessions/model';
import { apiClient, execute } from './client';

export function readRepository(
  id: SessionId,
  signal: AbortSignal,
): Promise<SessionSnapshot['repository']> {
  return execute(() =>
    apiClient.GET('/sessionData/{session_id}/repository', {
      params: { path: { session_id: id } },
      signal,
    }),
  );
}
