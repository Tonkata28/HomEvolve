import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SessionDto } from '@homevolve/shared';

const storage = vi.hoisted(() => ({
  value: null as string | null,
  get: vi.fn(async (): Promise<string | null> => storage.value),
  set: vi.fn(async (value: string): Promise<void> => {
    storage.value = value;
  }),
  clear: vi.fn(async (): Promise<void> => {
    storage.value = null;
  }),
}));
vi.mock('./token-store', () => ({ tokenStore: storage }));
vi.mock('../config', () => ({ config: { apiUrl: 'http://localhost:3000/api' } }));
vi.mock('../strings', () => ({
  lang: 'bg',
  t: {
    errors: {
      UNAUTHENTICATED: 'Влез отново в профила си.',
      unknown: 'Нещо се обърка.',
    },
  },
}));

const session = (accessToken = 'new-access', refreshToken = 'new-refresh'): SessionDto => ({
  accessToken,
  refreshToken,
  user: { id: 'user-1', email: 'user@example.com', fullName: 'Test User', emailVerified: true },
});
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
const unauthorized = () => json({ code: 'UNAUTHENTICATED' }, 401);

beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
  storage.value = 'stored-refresh';
  vi.stubGlobal('window', { sessionStorage: { removeItem: vi.fn() } });
  vi.stubGlobal('navigator', {});
});

describe('session recovery', () => {
  it('recovers a missing in-memory token instead of leaving a stale screen', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(json(session()))
      .mockResolvedValueOnce(json({ buildings: [] }));
    vi.stubGlobal('fetch', fetch);
    const client = await import('./api-client');
    await expect(client.api('GET', '/my-buildings')).resolves.toEqual({ buildings: [] });
    expect(fetch).toHaveBeenCalledTimes(3);
    expect(fetch.mock.calls[2]![1].headers.Authorization).toBe('Bearer new-access');
  });

  it('shares one refresh between simultaneous failed requests', async () => {
    let refreshes = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit) => {
        if (url.endsWith('/auth/refresh')) {
          refreshes++;
          return json(session());
        }
        return (init.headers as Record<string, string>).Authorization === 'Bearer new-access'
          ? json({ ok: true })
          : unauthorized();
      }),
    );
    const client = await import('./api-client');
    await Promise.all([client.api('GET', '/one'), client.api('GET', '/two')]);
    expect(refreshes).toBe(1);
  });

  it('reuses the current token when an older request reports 401 late', async () => {
    let late!: (value: Response) => void;
    let refreshes = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit) => {
        if (url.endsWith('/auth/refresh')) {
          refreshes++;
          return json(session());
        }
        if ((init.headers as Record<string, string>).Authorization === 'Bearer new-access')
          return json({ ok: true });
        if (url.endsWith('/late'))
          return new Promise<Response>((resolve) => {
            late = resolve;
          });
        return unauthorized();
      }),
    );
    const client = await import('./api-client');
    const pending = client.api('GET', '/late');
    await client.api('GET', '/first');
    late(unauthorized());
    await pending;
    expect(refreshes).toBe(1);
  });

  it('ends a revoked session and leaves a clear login notice', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(unauthorized()));
    const client = await import('./api-client');
    const listener = vi.fn();
    client.onSessionChange(listener);
    await expect(client.api('GET', '/my-buildings')).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenLastCalledWith(null);
    expect(storage.value).toBeNull();
    expect((await import('./return-to')).peekSignOutNotice()).toBe('Влез отново в профила си.');
    expect(
      (await import('./error-message')).errorMessage(
        new client.ApiRequestError(401, 'UNAUTHENTICATED' as never),
      ),
    ).toBe('Влез отново в профила си.');
  });

  it('leaves a stale signed-in screen even when its stored token has disappeared', async () => {
    storage.value = null;
    const fetch = vi.fn().mockResolvedValue(unauthorized());
    vi.stubGlobal('fetch', fetch);
    const client = await import('./api-client');
    const listener = vi.fn();
    client.onSessionChange(listener);
    await expect(client.api('GET', '/my-buildings')).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenLastCalledWith(null);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('signs out if the refreshed access token is also rejected, without a retry loop', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(unauthorized())
      .mockResolvedValueOnce(json(session()))
      .mockResolvedValueOnce(unauthorized());
    vi.stubGlobal('fetch', fetch);
    const client = await import('./api-client');
    const listener = vi.fn();
    client.onSessionChange(listener);
    await expect(client.api('GET', '/my-buildings')).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenLastCalledWith(null);
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it.each([429, 500, 503])('preserves the session when refresh returns %s', async (status) => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(unauthorized())
        .mockResolvedValueOnce(json({ code: 'INTERNAL' }, status)),
    );
    const client = await import('./api-client');
    const listener = vi.fn();
    client.onSessionChange(listener);
    await expect(client.api('GET', '/my-buildings')).rejects.toMatchObject({ status });
    expect(storage.value).toBe('stored-refresh');
    expect(listener).not.toHaveBeenCalledWith(null);
  });

  it('preserves the session when the network fails during refresh', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(unauthorized())
        .mockRejectedValueOnce(new TypeError('Network unavailable')),
    );
    const client = await import('./api-client');
    await expect(client.api('GET', '/my-buildings')).rejects.toMatchObject({ code: 'NETWORK' });
    expect(storage.value).toBe('stored-refresh');
  });

  it('does not refresh or sign out for a wrong login password', async () => {
    const fetch = vi.fn().mockResolvedValue(json({ code: 'INVALID_CREDENTIALS' }, 401));
    vi.stubGlobal('fetch', fetch);
    const client = await import('./api-client');
    await expect(client.api('POST', '/auth/login', {})).rejects.toMatchObject({
      code: 'INVALID_CREDENTIALS',
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(storage.value).toBe('stored-refresh');
  });

  it('also handles a bare 401 on a file download and ends a revoked session', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockResolvedValueOnce(json(session()))
      .mockResolvedValueOnce(new Response('', { status: 401 }));
    vi.stubGlobal('fetch', fetch);
    const client = await import('./api-client');
    const listener = vi.fn();
    client.onSessionChange(listener);
    await expect(client.apiFile('/report')).rejects.toMatchObject({ code: 'UNAUTHENTICATED' });
    expect(listener).toHaveBeenLastCalledWith(null);
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it('serializes rotating refresh tokens between two tabs', async () => {
    let queue: Promise<unknown> = Promise.resolve();
    vi.stubGlobal('navigator', {
      locks: {
        request: vi.fn((_name: string, run: () => Promise<unknown>) => {
          const next = queue.then(run);
          queue = next.catch(() => undefined);
          return next;
        }),
      },
    });
    const presented: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_url: string, init: RequestInit) => {
        presented.push(JSON.parse(init.body as string).refreshToken);
        return json(session('access', `refresh-${presented.length}`));
      }),
    );
    const tabOne = await import('./api-client');
    vi.resetModules();
    const tabTwo = await import('./api-client');
    await Promise.all([tabOne.refreshSession(), tabTwo.refreshSession()]);
    expect(presented).toEqual(['stored-refresh', 'refresh-1']);
    expect(storage.value).toBe('refresh-2');
  });
});
