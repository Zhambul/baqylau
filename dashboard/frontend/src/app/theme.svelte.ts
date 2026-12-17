import { readGlobalApplication, saveTheme } from '../api/application';
import type { Theme, ThemeSetting } from '../application/model';

export class DashboardTheme {
  private saved = $state.raw<ThemeSetting>({
    theme:
      document.documentElement.dataset.theme === 'light' ? 'light' : 'dark',
    revision: -1,
  });
  private pending = $state<Theme | null>(null);
  readonly current = $derived(this.pending ?? this.saved.theme);
  readonly busy = $derived(this.pending !== null);

  // The write response and the live stream can arrive in either order.
  accept(setting: ThemeSetting): void {
    if (setting.revision > this.saved.revision) this.saved = setting;
  }

  async toggle(): Promise<void> {
    if (this.busy) return;
    const next = this.current === 'dark' ? 'light' : 'dark';
    this.pending = next;
    try {
      this.accept(await saveTheme(next));
    } catch (error) {
      // The server can commit the change before the connection fails.
      const snapshot = await readGlobalApplication().catch(() => null);
      if (snapshot !== null) this.accept(snapshot.preferences.theme);
      if (this.saved.theme !== next) throw error;
    } finally {
      this.pending = null;
    }
  }
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  root.dataset.theme = theme;
  const scheme = document.querySelector<HTMLMetaElement>(
    'meta[name="color-scheme"]',
  );
  if (scheme) scheme.content = theme;
  const color = document.querySelector<HTMLMetaElement>(
    'meta[name="theme-color"]',
  );
  if (color)
    color.content = getComputedStyle(root).getPropertyValue('--bg').trim();
}
