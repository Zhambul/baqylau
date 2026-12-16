import { afterEach, describe, expect, it, vi } from 'vitest';

import { StreamRecovery } from './stream-recovery';

describe('stream recovery', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('retries immediately, then increases the delay until the stream opens', () => {
    vi.useFakeTimers();
    const reconnect = vi.fn();
    const recovery = new StreamRecovery(reconnect);
    for (const delay of [0, 500, 1000, 2000, 4000, 4000]) {
      recovery.disconnected();
      recovery.disconnected();
      if (delay > 0) vi.advanceTimersByTime(delay - 1);
      expect(reconnect).not.toHaveBeenCalled();
      vi.advanceTimersByTime(delay === 0 ? 0 : 1);
      expect(reconnect).toHaveBeenCalledOnce();
      reconnect.mockClear();
    }
    recovery.opened();
    recovery.disconnected();
    vi.advanceTimersByTime(0);
    expect(reconnect).toHaveBeenCalledOnce();
  });

  it('cancels a pending retry on return', () => {
    vi.useFakeTimers();
    const reconnect = vi.fn();
    const recovery = new StreamRecovery(reconnect);
    recovery.disconnected();
    recovery.resume();
    vi.runAllTimers();
    expect(reconnect).toHaveBeenCalledOnce();
  });

  it('keeps the native reconnect when the stream opens first', () => {
    vi.useFakeTimers();
    const reconnect = vi.fn();
    const recovery = new StreamRecovery(reconnect);

    recovery.disconnected();
    recovery.opened();
    vi.runAllTimers();

    expect(reconnect).not.toHaveBeenCalled();
  });

  it('does not reconnect after its owner is destroyed', () => {
    vi.useFakeTimers();
    const reconnect = vi.fn();
    const recovery = new StreamRecovery(reconnect);

    recovery.disconnected();
    recovery.destroy();
    recovery.disconnected();
    vi.runAllTimers();

    expect(reconnect).not.toHaveBeenCalled();
  });
});
