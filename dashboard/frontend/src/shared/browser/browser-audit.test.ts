import { afterEach, describe, expect, it, vi } from 'vitest';

import { deliverBrowserEvents } from '../../api/browser-telemetry';
import { clientId, deviceId } from '../../app/domain-ids';
import { BrowserAudit } from './browser-audit';

vi.mock('../../api/browser-telemetry', () => ({
  deliverBrowserEvents: vi.fn(),
}));

describe('browser audit', () => {
  afterEach(() => {
    vi.mocked(deliverBrowserEvents).mockReset();
  });

  it('sends an event that occurs while a batch is in flight', async () => {
    const delivered: string[] = [];
    let release: (result: 'delivered') => void = () => undefined;
    vi.mocked(deliverBrowserEvents).mockImplementationOnce((batch) => {
      delivered.push(...batch.events.map((event) => event.name));
      return new Promise((resolve) => {
        release = resolve;
      });
    });
    const audit = new BrowserAudit(
      clientId('client'),
      deviceId('device'),
      () => ({}),
    );
    audit.record(null, 'boot');
    const flushing = audit.flush();
    // The stream drops while the first batch is in flight.
    audit.markStream('global', false);
    release('delivered');
    await flushing;
    vi.mocked(deliverBrowserEvents).mockImplementation((batch) => {
      delivered.push(...batch.events.map((event) => event.name));
      return Promise.resolve('delivered');
    });
    await audit.flush();
    audit.destroy();

    expect(delivered).toEqual(['boot', 'sse.drop']);
  });
});
