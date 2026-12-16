import { afterEach, describe, expect, it, vi } from 'vitest';

import { autoGrow } from './auto-grow';

describe('autoGrow', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('leaves sizing to the browser when it supports field sizing', () => {
    vi.spyOn(CSS, 'supports').mockReturnValue(true);
    const textarea = document.createElement('textarea');
    const measure = vi.spyOn(textarea, 'scrollHeight', 'get');
    const action = autoGrow(textarea, 'first line');
    textarea.dispatchEvent(new Event('input'));
    action?.update?.('short');
    expect(measure).not.toHaveBeenCalled();
  });

  it('keeps the full content visible without native field sizing', () => {
    vi.spyOn(CSS, 'supports').mockReturnValue(false);
    const textarea = document.createElement('textarea');
    let scrollHeight = 48;
    Object.defineProperty(textarea, 'scrollHeight', {
      get: () => scrollHeight,
    });

    const action = autoGrow(textarea, 'first line');
    expect(textarea.style.height).toBe('48px');

    scrollHeight = 144;
    textarea.value = 'more lines';
    textarea.dispatchEvent(new Event('input'));
    expect(textarea.style.height).toBe('144px');

    scrollHeight = 24;
    action?.update?.('more lines');
    expect(textarea.style.height).toBe('144px');
    textarea.value = 'short';
    action?.update?.('short');
    expect(textarea.style.height).toBe('24px');
    action?.destroy?.();
  });
});
