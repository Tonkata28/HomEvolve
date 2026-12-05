import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { describe, expect, it, vi } from 'vitest';

const source = readFileSync(new URL('../../public/push-sw.js', import.meta.url), 'utf8');

function worker(windows: unknown[] = []) {
  const handlers: Record<string, (event: unknown) => void> = {};
  const showNotification = vi.fn(async () => undefined);
  const openWindow = vi.fn(async () => undefined);
  const self = {
    addEventListener: (type: string, handler: (event: unknown) => void) => {
      handlers[type] = handler;
    },
    registration: { showNotification },
    location: { origin: 'https://homevolve.test' },
    clients: { matchAll: vi.fn(async () => windows), openWindow },
  };
  vm.runInNewContext(source, { self, URL, encodeURIComponent });
  const dispatch = async (type: string, data: Record<string, unknown>) => {
    let completed: Promise<unknown> | undefined;
    handlers[type]!({
      ...data,
      waitUntil: (promise: Promise<unknown>) => {
        completed = promise;
      },
    });
    await completed;
  };
  return { dispatch, showNotification, openWindow };
}

const payload = {
  id: 'notice-1',
  title: 'Ново събрание',
  body: 'Утре в 18:00',
  url: '/buildings/one/community',
};

describe('Web Push service worker', () => {
  it('shows a system notification with the app in front', async () => {
    const w = worker([
      { focused: true, visibilityState: 'visible', url: 'https://homevolve.test/home' },
    ]);
    await w.dispatch('push', { data: { json: () => payload } });
    expect(w.showNotification).toHaveBeenCalledWith(
      payload.title,
      expect.objectContaining({
        body: payload.body,
        tag: payload.id,
        data: { id: payload.id, url: payload.url },
      }),
    );
  });

  it('shows the same notification with every app tab closed', async () => {
    const w = worker();
    await w.dispatch('push', { data: { json: () => payload } });
    expect(w.showNotification).toHaveBeenCalledTimes(1);
  });

  it('uses the notification id as a tag, to replace duplicate deliveries', async () => {
    const w = worker();
    await w.dispatch('push', { data: { json: () => payload } });
    await w.dispatch('push', { data: { json: () => payload } });
    expect(
      w.showNotification.mock.calls.map(
        (call) => (call as unknown as [string, { tag: string }])[1].tag,
      ),
    ).toEqual(['notice-1', 'notice-1']);
  });

  it.each([null, [], 'invalid'])('handles an unexpected JSON payload: %s', async (value) => {
    const w = worker();
    await w.dispatch('push', { data: { json: () => value } });
    expect(w.showNotification).toHaveBeenCalledWith('HomEvolve', expect.anything());
  });

  it('falls back to plain text for a non-JSON push', async () => {
    const w = worker();
    await w.dispatch('push', {
      data: {
        json: () => {
          throw new Error('Invalid JSON');
        },
        text: () => 'Нова информация',
      },
    });
    expect(w.showNotification).toHaveBeenCalledWith(
      'HomEvolve',
      expect.objectContaining({ body: 'Нова информация' }),
    );
  });

  it('focuses an existing app window and passes the notification target', async () => {
    const existing = {
      url: 'https://homevolve.test/home',
      focus: vi.fn(async () => undefined),
      postMessage: vi.fn(),
    };
    const w = worker([existing]);
    const close = vi.fn();
    await w.dispatch('notificationclick', { notification: { close, data: payload } });
    expect(close).toHaveBeenCalled();
    expect(existing.focus).toHaveBeenCalled();
    expect(existing.postMessage).toHaveBeenCalledWith({
      type: 'push-open',
      path: '/notifications/open?id=notice-1&to=%2Fbuildings%2Fone%2Fcommunity',
    });
    expect(w.openWindow).not.toHaveBeenCalled();
  });

  it('opens the app if there is no existing window', async () => {
    const w = worker();
    await w.dispatch('notificationclick', { notification: { close: vi.fn(), data: payload } });
    expect(w.openWindow).toHaveBeenCalledWith(
      '/notifications/open?id=notice-1&to=%2Fbuildings%2Fone%2Fcommunity',
    );
  });

  it('keeps a supplied outside target encoded inside the app route', async () => {
    const w = worker();
    await w.dispatch('notificationclick', {
      notification: { close: vi.fn(), data: { id: '1', url: 'https://outside.test' } },
    });
    expect(w.openWindow).toHaveBeenCalledWith(
      '/notifications/open?id=1&to=https%3A%2F%2Foutside.test',
    );
  });
});
