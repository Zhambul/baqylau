/** Keep the request and its result with the entry, even when the user closes the command. */
export class DeferredResult {
  text = $state<string | null>(null);
  failed = $state(false);
  private request: Promise<void> | null = null;

  constructor(
    readonly lines: number,
    private readonly read: () => Promise<string>,
  ) {}

  load(): Promise<void> {
    this.request ??= this.read().then(
      (text) => {
        this.text = text;
      },
      () => {
        this.failed = true;
      },
    );
    return this.request;
  }

  retry(): void {
    this.failed = false;
    this.request = null;
    void this.load();
  }
}
