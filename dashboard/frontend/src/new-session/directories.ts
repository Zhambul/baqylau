export function isSuggestedDirectory(path: string): boolean {
  return !/^\/(tmp|private)(?:\/|$)/i.test(path);
}

// Keep full paths if the session history contains more than one user.
export function commonHome(paths: readonly string[]): string {
  let home = '';
  for (const path of paths) {
    const prefix = /^\/Users\/[^/]+/.exec(path)?.[0];
    if (!prefix || prefix === '/Users/Shared') continue;
    if (home && home !== prefix) return '';
    home = prefix;
  }
  return home;
}

export function directoryLabel(path: string, home: string): string {
  return home && (path === home || path.startsWith(home + '/'))
    ? '~' + path.slice(home.length)
    : path;
}

export function directoryPath(label: string, home: string): string {
  return home && (label === '~' || label.startsWith('~/'))
    ? home + label.slice(1)
    : label;
}
