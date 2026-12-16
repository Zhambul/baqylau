import pLimit from 'p-limit';
import { SvelteMap, SvelteSet } from 'svelte/reactivity';

import { readRepository } from '../api/repositories';
import type { Session, SessionSnapshot } from './model';

/** Share a Git read across cards and the header. Leave HTTP capacity for controls. */
export class RepositoryBadges {
  private readonly reads = pLimit(2);
  private readonly pending = new SvelteSet<string>();
  private readonly controller = new AbortController();
  private readonly values = new SvelteMap<
    string,
    SessionSnapshot['repository']
  >();

  get(directory: string): SessionSnapshot['repository'] {
    return this.values.get(directory) ?? null;
  }

  async refresh({ sessionId, workingDirectory }: Session): Promise<void> {
    if (this.pending.has(workingDirectory) || this.controller.signal.aborted)
      return;
    this.pending.add(workingDirectory);
    const { signal } = this.controller;
    try {
      const status = await this.reads(() => readRepository(sessionId, signal));
      if (!signal.aborted) this.values.set(workingDirectory, status);
    } catch {
      // An unavailable badge must not stop a session from opening.
    } finally {
      this.pending.delete(workingDirectory);
    }
  }

  destroy(): void {
    this.controller.abort();
    this.values.clear();
  }
}
