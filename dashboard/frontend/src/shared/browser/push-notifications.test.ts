import { afterEach, describe, expect, it, vi } from 'vitest';

import { deviceId } from '../../app/domain-ids';
import { registerPushSubscription } from '../../api/application';
import {
  PushNotificationController,
  urlBase64Bytes,
} from './push-notifications';

describe('push notification helpers', () => {
  it('decodes an unpadded base64url server key', () => {
    expect([...urlBase64Bytes('AQID-_8')]).toEqual([1, 2, 3, 251, 255]);
  });
});

vi.mock('../../api/application', () => ({
  readPushConfiguration: vi
    .fn()
    .mockResolvedValue({ enabled: true, key: 'AQID' }),
  registerPushSubscription: vi.fn(),
}));
vi.mock('../../api/session-data', () => ({
  readSessionList: vi.fn().mockResolvedValue({ sessions: [] }),
}));

describe('foreground push recovery', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.removeItem('baqylau-push-server-key');
    vi.clearAllMocks();
  });

  it('keeps a valid subscription, repairs a missing one and removes stale alerts', async () => {
    const unsubscribe = vi.fn();
    const close = vi.fn();
    const subscription = {
      options: { applicationServerKey: new Uint8Array([1, 2, 3]).buffer },
      expirationTime: null,
      unsubscribe,
      toJSON: () => ({
        endpoint: 'https://example.org/push',
        keys: { auth: 'a', p256dh: 'k' },
      }),
    };
    const subscribe = vi.fn().mockResolvedValue(subscription);
    const getSubscription = vi
      .fn()
      .mockResolvedValueOnce(subscription)
      .mockResolvedValue(null);
    const registration = {
      pushManager: { getSubscription, subscribe },
      getNotifications: vi
        .fn()
        .mockResolvedValueOnce([])
        .mockResolvedValue([{ data: { session_id: 'old' }, close }]),
    };
    vi.stubGlobal('PushManager', vi.fn());
    vi.stubGlobal('Notification', { permission: 'granted' });
    vi.stubGlobal('navigator', {
      userAgent: 'test',
      serviceWorker: {
        register: vi.fn(),
        ready: Promise.resolve(registration),
      },
    });
    const failure = vi.fn();
    const controller = new PushNotificationController(
      deviceId('tablet'),
      failure,
    );
    try {
      await controller.start();
      expect(unsubscribe).not.toHaveBeenCalled();
      expect(subscribe).not.toHaveBeenCalled();
      document.dispatchEvent(new Event('visibilitychange'));
      document.dispatchEvent(new Event('visibilitychange'));
      await vi.waitFor(() => {
        expect(registerPushSubscription).toHaveBeenCalledTimes(2);
      });
      expect(subscribe).toHaveBeenCalledOnce();
      expect(close).toHaveBeenCalledOnce();
      expect(failure).not.toHaveBeenCalled();
    } finally {
      controller.destroy();
    }
  });
});
