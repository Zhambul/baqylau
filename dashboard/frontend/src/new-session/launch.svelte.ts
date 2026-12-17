import { HttpFailure } from '../api/client';
import { launchSession } from '../api/new-session';
import type { TelemetryFields } from '../api/browser-telemetry';
import type { SessionId } from '../app/domain-ids';
import type { SessionSnapshot } from '../sessions/model';
import type { BrowserAudit } from '../shared/browser/browser-audit';
import { newRequestId } from '../shared/browser/identity';
import type { LaunchDisplay, LaunchInput, NewSessionSeed } from './model';

const TIMEOUT_MS = 120_000;

/** One local request. Only the harness can supply its session ID. */
export class Launch {
  readonly id = newRequestId();
  readonly startedAt = Date.now();
  readonly input: LaunchInput;
  readonly display: LaunchDisplay;
  readonly retry: NewSessionSeed | null;
  private readonly audit: BrowserAudit;
  private timer: ReturnType<typeof setTimeout> | null = null;
  windowId: string | null = null;
  directory = $state('');
  draft = $state('');
  failure = $state<string | null>(null);

  constructor(
    input: LaunchInput,
    display: LaunchDisplay,
    audit: BrowserAudit,
    retry: NewSessionSeed | null,
  ) {
    this.input = input;
    this.display = display;
    this.audit = audit;
    this.retry = retry;
    this.draft = retry?.followUp ?? '';
    this.directory = input.workingDirectory;
  }

  get status(): string {
    if (this.failure !== null) return 'launch failed';
    return this.display.mode === 'resume'
      ? 'resuming session'
      : 'starting session';
  }

  async start(onTimeout: () => void): Promise<void> {
    this.timer = setTimeout(() => {
      this.record('timeout');
      onTimeout();
    }, TIMEOUT_MS);
    this.record('request', {
      characters: this.input.initialText?.length ?? 0,
      attachments: this.input.attachments.length,
    });
    try {
      const result = await launchSession(this.input);
      if (result.status !== 'started' || result.windowId === null)
        throw new Error(result.reason ?? 'The terminal did not open a window.');
      this.windowId = result.windowId;
      this.directory = result.workingDirectory ?? this.directory;
      this.record('started', { window_id: result.windowId });
    } catch (error) {
      this.record('failed', {
        status: error instanceof HttpFailure ? error.status : null,
      });
      throw error;
    }
  }

  matches(snapshot: SessionSnapshot): boolean {
    if (this.failure !== null || !snapshot.live || this.windowId === null)
      return false;
    const resumeId = this.input.resumeSessionId;
    if (resumeId !== null) return snapshot.session.sessionId === resumeId;
    return (
      snapshot.windowId === this.windowId &&
      snapshot.session.harness === this.input.harness
    );
  }

  record(
    phase: string,
    details: TelemetryFields = {},
    sessionId: SessionId | null = this.input.resumeSessionId,
  ): void {
    this.audit.record(
      sessionId,
      `${this.display.mode === 'resume' ? 'resume' : 'launch'}.${phase}`,
      {
        launch_id: this.id,
        harness: this.input.harness,
        elapsed_ms: Date.now() - this.startedAt,
        ...details,
      },
    );
  }

  stop(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }
}
