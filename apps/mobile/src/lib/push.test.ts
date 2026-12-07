import { beforeEach, describe, expect, it, vi } from 'vitest';

const api = vi.hoisted(() => vi.fn());
vi.mock('./api-client', () => ({ api, onBeforeSignOut: vi.fn() }));
vi.mock('@capacitor/core', () => ({ Capacitor: { isNativePlatform: () => false } }));
vi.mock('@capacitor/push-notifications', () => ({ PushNotifications: {} }));
vi.mock('@capacitor/preferences', () => ({ Preferences: {} }));

const subscription = {
  endpoint: 'https://fcm.googleapis.com/fcm/send/test-device',
  toJSON: () => ({ keys: { p256dh: 'public-browser-key', auth: 'test-auth-key' } }),
  unsubscribe: vi.fn(async () => true),
};
let requestPermission: ReturnType<typeof vi.fn>;
let subscribe: ReturnType<typeof vi.fn>;
let getSubscription: ReturnType<typeof vi.fn>;
let register: ReturnType<typeof vi.fn>;
let listeners: Partial<Record<string, () => void>>;

beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
  requestPermission = vi.fn(async () => 'granted');
  subscribe = vi.fn(async () => subscription);
  getSubscription = vi.fn(async () => null as typeof subscription | null);
  const registration = { pushManager: { subscribe, getSubscription } };
  register = vi.fn(async () => registration);
  vi.stubGlobal('Notification', { permission: 'granted', requestPermission });
  listeners = {};
  vi.stubGlobal('window', {
    isSecureContext: true,
    PushManager: {},
    Notification: {},
    addEventListener: vi.fn((type: string, fn: () => void) => (listeners[type] = fn)),
    removeEventListener: vi.fn((type: string) => delete listeners[type]),
  });
  const stored = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => stored.get(k) ?? null,
    setItem: (k: string, v: string) => stored.set(k, v),
    removeItem: (k: string) => stored.delete(k),
  });
  vi.stubGlobal('navigator', {
    serviceWorker: {
      register,
      ready: Promise.resolve(registration),
      getRegistration: vi.fn(async () => registration),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    },
  });
  api.mockImplementation(async (_method: string, path: string) =>
    path === '/push/config' ? { webPublicKey: 'AQID', android: false } : undefined,
  );
});

describe('browser push subscriptions', () => {
  it('asks permission after enabling and saves the real browser subscription', async () => {
    const push = await import('./push');
    await expect(push.enablePush()).resolves.toBe('on');
    expect(requestPermission).toHaveBeenCalledTimes(1);
    expect(register).toHaveBeenCalledWith('/push-sw.js');
    expect(subscribe).toHaveBeenCalledWith(expect.objectContaining({ userVisibleOnly: true }));
    expect(api).toHaveBeenCalledWith('POST', '/push/subscriptions', {
      platform: 'web',
      address: subscription.endpoint,
      keys: { p256dh: 'public-browser-key', auth: 'test-auth-key' },
    });
  });

  it('does not subscribe or report success if permission is denied', async () => {
    requestPermission.mockResolvedValue('denied');
    const push = await import('./push');
    await expect(push.enablePush()).resolves.toBe('blocked');
    expect(subscribe).not.toHaveBeenCalled();
    expect(api).not.toHaveBeenCalledWith('POST', '/push/subscriptions', expect.anything());
  });

  it('leaves push off if the permission prompt is dismissed', async () => {
    requestPermission.mockResolvedValue('default');
    const push = await import('./push');
    await expect(push.enablePush()).resolves.toBe('off');
    expect(subscribe).not.toHaveBeenCalled();
  });

  it('reports unsupported without registering when the server has no VAPID keys', async () => {
    api.mockResolvedValue({ webPublicKey: null, android: false });
    const push = await import('./push');
    await expect(push.enablePush()).resolves.toBe('unsupported');
    expect(requestPermission).not.toHaveBeenCalled();
  });

  it('asks once, at the first tap after sign-in, and then switches push on', async () => {
    vi.stubGlobal('Notification', { permission: 'default', requestPermission });
    const push = await import('./push');
    await push.resumePush();
    expect(requestPermission).not.toHaveBeenCalled(); // never without a tap
    listeners.pointerup?.();
    expect(requestPermission).toHaveBeenCalledTimes(1); // still inside the tap
    await vi.waitFor(() => expect(subscribe).toHaveBeenCalledTimes(1));
    expect(listeners.pointerup).toBeUndefined();
    await push.resumePush();
    expect(listeners.pointerup).toBeUndefined(); // asked already: the bell card remains
  });

  it('switches on without asking where permission was given before', async () => {
    const push = await import('./push');
    await push.resumePush();
    expect(requestPermission).not.toHaveBeenCalled();
    expect(subscribe).toHaveBeenCalledTimes(1);
  });

  it('stays off on a device where the person switched it off', async () => {
    getSubscription.mockResolvedValue(subscription);
    const push = await import('./push');
    await push.disablePush();
    getSubscription.mockResolvedValue(null);
    await push.resumePush();
    expect(subscribe).not.toHaveBeenCalled();
    await push.enablePush();
    expect(subscribe).toHaveBeenCalledTimes(1);
  });

  it('does not ask on the sign-in screen after signing out', async () => {
    vi.stubGlobal('Notification', { permission: 'default', requestPermission });
    const push = await import('./push');
    await push.resumePush();
    await push.forgetPushBeforeSignOut();
    expect(listeners.pointerup).toBeUndefined();
  });

  it('reuses an existing subscription and attaches it to the current account', async () => {
    getSubscription.mockResolvedValue(subscription);
    const push = await import('./push');
    await push.resumePush();
    expect(api).toHaveBeenCalledWith(
      'POST',
      '/push/subscriptions',
      expect.objectContaining({ address: subscription.endpoint }),
    );
    expect(subscribe).not.toHaveBeenCalled();
  });

  it('does not claim push is enabled when the server rejects registration', async () => {
    api.mockImplementation(async (_method: string, path: string) => {
      if (path === '/push/config') return { webPublicKey: 'AQID', android: false };
      throw new Error('registration failed');
    });
    const push = await import('./push');
    await expect(push.enablePush()).rejects.toThrow('registration failed');
  });

  it('on iPhone outside the home screen it explains how to add the app instead of failing', async () => {
    const nav = navigator as unknown as Record<string, unknown>;
    nav.userAgent =
      'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) CriOS/131.0 Mobile Safari/604.1';
    const push = await import('./push');
    await expect(push.pushState()).resolves.toBe('install');
    nav.standalone = true; // opened from the home screen: an ordinary switch again
    await expect(push.pushState()).resolves.toBe('off');
  });

  it('removes this device on explicit sign-out', async () => {
    getSubscription.mockResolvedValue(subscription);
    const push = await import('./push');
    await push.forgetPushBeforeSignOut();
    expect(api).toHaveBeenCalledWith('POST', '/push/subscriptions/remove', {
      address: subscription.endpoint,
    });
  });

  it('unsubscribes locally when push is switched off', async () => {
    getSubscription.mockResolvedValue(subscription);
    const push = await import('./push');
    await expect(push.disablePush()).resolves.toBe('off');
    expect(subscription.unsubscribe).toHaveBeenCalledTimes(1);
  });
});
