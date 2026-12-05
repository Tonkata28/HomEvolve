import { ApiErrorBody, ErrorCode, SessionDto } from '@homevolve/shared';
import { config } from '../config';
import { tokenStore } from './token-store';
import { lang, t } from '../strings';
import { clearSignOutNotice, setSignOutNotice } from './return-to';
import { englishLabels } from './server-labels';

/** Thrown for every failed API call, so screens handle one error type. */
export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    /** A shared ErrorCode, or 'NETWORK' when the server could not be reached. */
    readonly code: ErrorCode | 'NETWORK',
    readonly fields: Record<string, string> = {},
  ) {
    super(code);
    this.name = 'ApiRequestError';
  }
}

type SessionListener = (session: SessionDto | null) => void;

let accessToken: string | null = null;
let sessionListener: SessionListener = () => {};
/** One refresh at a time: parallel requests that hit 401 all wait for the same call. */
let refreshInFlight: Promise<SessionDto | null> | null = null;

/** The auth provider subscribes here to learn when the session changes or ends. */
export function onSessionChange(listener: SessionListener): void {
  sessionListener = listener;
}

/**
 * The current access token for the real-time line (lib/realtime.ts), refreshed first if missing.
 * Returns null when signed out.
 */
export async function currentAccessToken(): Promise<string | null> {
  if (accessToken) return accessToken;
  const session = await refreshSession().catch(() => null);
  return session?.accessToken ?? null;
}

/** Called when the real-time line says the token expired: get a fresh one. */
export async function renewAccessToken(): Promise<string | null> {
  const session = await refreshSession().catch(() => null);
  return session?.accessToken ?? null;
}

/** Remembers a session returned by login, verification or refresh. */
export async function adoptSession(session: SessionDto): Promise<void> {
  clearSignOutNotice();
  accessToken = session.accessToken;
  await tokenStore.set(session.refreshToken);
  sessionListener(session);
}

export async function dropSession(): Promise<void> {
  accessToken = null;
  try {
    window.sessionStorage.removeItem('profile-change');
  } finally {
    try {
      await tokenStore.clear();
    } finally {
      sessionListener(null);
    }
  }
}

async function expireSession(): Promise<void> {
  setSignOutNotice(t.errors.UNAUTHENTICATED);
  await dropSession();
}

/** Uses the stored refresh token to get a fresh session; returns null when signed out. */
export function refreshSession(expired = false): Promise<SessionDto | null> {
  const refresh = async (): Promise<SessionDto | null> => {
    const refreshToken = await tokenStore.get();
    if (!refreshToken) {
      // A stale signed-in screen (for example after a development reload) must also leave.
      if (expired) await expireSession();
      else await dropSession();
      return null;
    }
    let session: SessionDto;
    try {
      session = await rawRequest<SessionDto>('POST', '/auth/refresh', { refreshToken });
    } catch (error) {
      // Network failures, 429 and server failures do not invalidate a stored session.
      if (!(error instanceof ApiRequestError) || ![401, 403].includes(error.status)) throw error;
      await expireSession();
      return null;
    }
    await adoptSession(session);
    return session;
  };
  refreshInFlight ??= (async () => {
    try {
      // Refresh tokens rotate. Serialize across browser tabs, and read storage inside the lock,
      // so another tab never presents a token which this tab has already exchanged.
      if (typeof navigator !== 'undefined' && navigator.locks) {
        return await navigator.locks.request('homevolve.session-refresh', refresh);
      }
      return await refresh();
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

/** Work to finish while the session still exists, such as forgetting this device's push (push.ts). */
const beforeSignOut: (() => Promise<void>)[] = [];
export function onBeforeSignOut(task: () => Promise<void>): void {
  beforeSignOut.push(task);
}

export async function signOut(): Promise<void> {
  await Promise.all(beforeSignOut.map((task) => task().catch(() => undefined)));
  const refreshToken = await tokenStore.get();
  if (refreshToken) {
    // Best effort: the local session ends even if the server cannot be reached.
    await rawRequest('POST', '/auth/logout', { refreshToken }).catch(() => undefined);
  }
  await dropSession();
}

/**
 * Calls the API. Adds the access token, and on 401 refreshes the session once and retries.
 * Returns undefined for responses without a body (204 and 202).
 */
export function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  return withSession((token) => rawRequest<T>(method, path, body, token));
}

function needsSession(error: unknown): error is ApiRequestError {
  return (
    error instanceof ApiRequestError &&
    error.status === 401 &&
    error.code !== ErrorCode.INVALID_CREDENTIALS
  );
}

/** Recover once, including when the in-memory token was lost; never loop on a revoked session. */
async function withSession<T>(send: (token: string | null) => Promise<T>): Promise<T> {
  const sentToken = accessToken;
  try {
    return await send(sentToken);
  } catch (error) {
    if (!needsSession(error)) throw error;
    // A slow 401 may arrive after another request has already refreshed. Use that result.
    const retryToken =
      accessToken && accessToken !== sentToken
        ? accessToken
        : (await refreshSession(true))?.accessToken;
    if (!retryToken) throw new ApiRequestError(401, ErrorCode.UNAUTHENTICATED);
    try {
      return await send(retryToken);
    } catch (retryError) {
      if (needsSession(retryError) && accessToken === retryToken) await expireSession();
      throw retryError;
    }
  }
}

/** Downloads a file with the same token recovery and sign-out handling as JSON requests. */
export function apiFile(path: string): Promise<Blob> {
  return withSession(async (token) => {
    let response: Response;
    try {
      response = await fetch(`${config.apiUrl}${path}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    } catch {
      throw new ApiRequestError(0, 'NETWORK');
    }
    if (!response.ok) {
      throw new ApiRequestError(
        response.status,
        response.status === 401 ? ErrorCode.UNAUTHENTICATED : ErrorCode.INTERNAL,
      );
    }
    return response.blob();
  });
}

async function rawRequest<T>(
  method: string,
  path: string,
  body?: unknown,
  token?: string | null,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${config.apiUrl}${path}`, {
      method,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiRequestError(0, 'NETWORK');
  }

  if (response.ok) {
    const text = await response.text();
    const data = text ? JSON.parse(text) : undefined;
    return (lang === 'en' ? englishLabels(data) : data) as T;
  }

  const errorBody = (await response.json().catch(() => null)) as ApiErrorBody | null;
  throw new ApiRequestError(
    response.status,
    errorBody?.code ?? (response.status === 401 ? ErrorCode.UNAUTHENTICATED : ErrorCode.INTERNAL),
    errorBody?.fields,
  );
}
