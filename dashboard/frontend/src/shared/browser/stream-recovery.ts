const MAX_DELAY_MS = 4_000;

export class StreamRecovery {
  private timer: ReturnType<typeof setTimeout> | null = null;
  private destroyed = false;

  private delay = 0;

  constructor(private readonly reconnect: () => void) {}

  resume(): void {
    if (this.destroyed) return;
    this.opened();
    this.reconnect();
  }

  disconnected(): void {
    if (this.destroyed || this.timer !== null) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.reconnect();
    }, this.delay);
    this.delay =
      this.delay === 0 ? 500 : Math.min(MAX_DELAY_MS, this.delay * 2);
  }

  opened(): void {
    this.delay = 0;
    this.cancel();
  }

  destroy(): void {
    this.destroyed = true;
    this.cancel();
  }

  private cancel(): void {
    if (this.timer === null) return;
    clearTimeout(this.timer);
    this.timer = null;
  }
}
