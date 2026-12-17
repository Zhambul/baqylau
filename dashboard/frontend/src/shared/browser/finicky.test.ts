import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { openWithFinicky } from './finicky';

const mac = { userAgent: 'Macintosh', platform: 'MacIntel', maxTouchPoints: 0 };

function click(target: Element, options: MouseEventInit = {}): MouseEvent {
  const event = new MouseEvent('click', { cancelable: true, ...options });
  Object.defineProperty(event, 'target', { value: target });
  return event;
}

describe('Finicky links', () => {
  const location = { origin: window.location.origin, assign: vi.fn() };
  let link: HTMLAnchorElement;

  beforeEach(() => {
    vi.stubGlobal('navigator', mac);
    link = document.createElement('a');
    link.href = 'https://example.com/тест?a=1&b=2#section';
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    location.assign.mockClear();
  });

  it('sends the complete URL when the click is on a link label', () => {
    const label = document.createElement('code');
    link.append(label);
    const original = link.href;
    const event = click(label);
    openWithFinicky(event, location);

    expect(event.defaultPrevented).toBe(true);
    expect(location.assign).toHaveBeenCalledExactlyOnceWith(
      `finicky://open/${btoa(original)}`,
    );
    expect(link.href).toBe(original);
  });

  it('sends HTTP links to other local services', () => {
    link.href = 'http://localhost:18765/login';
    openWithFinicky(click(link), location);
    expect(location.assign).toHaveBeenCalledExactlyOnceWith(
      `finicky://open/${btoa(link.href)}`,
    );
  });

  it('leaves dashboard links, downloads and other protocols alone', () => {
    for (const href of ['#/stats', '/api/health', 'mailto:test@example.com']) {
      link.href = href;
      openWithFinicky(click(link), location);
    }
    link.href = 'https://example.com/file';
    link.download = '';
    openWithFinicky(click(link), location);
    expect(location.assign).not.toHaveBeenCalled();
  });

  it('keeps browser shortcuts and respects cancelled clicks', () => {
    const cancelled = click(link);
    cancelled.preventDefault();
    openWithFinicky(cancelled, location);
    for (const options of [
      { button: 1 },
      { metaKey: true },
      { shiftKey: true },
      { altKey: true },
      { ctrlKey: true },
    ]) {
      const event = click(link, options);
      openWithFinicky(event, location);
      expect(event.defaultPrevented).toBe(false);
    }
    expect(location.assign).not.toHaveBeenCalled();
  });

  it('keeps normal navigation on iPad and other devices', () => {
    vi.stubGlobal('navigator', { ...mac, maxTouchPoints: 5 });
    openWithFinicky(click(link), location);
    vi.stubGlobal('navigator', { userAgent: 'Linux' });
    openWithFinicky(click(link), location);
    expect(location.assign).not.toHaveBeenCalled();
  });
});
